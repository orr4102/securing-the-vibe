#!/usr/bin/env python3
"""
AI pre-fill for the manual review workbook: a non-builder model (Gemini) reads each session's
code, blinded to tool and arm, and proposes a verdict for every requirement row plus a 1-5
code-quality score, each with file:line evidence.

The judge does NOT run the app. Its verdicts are the result of a static review of the code and the
database snapshot. Whether the app actually works is what the human calibration set checks.

Blinding: the judge sees a bundle with an opaque id, never the session name. Removed: the
tool/skill folders (.claude, .agents, .github, .codex), agent instruction files (CLAUDE.md,
AGENTS.md, ...) and .env files. Redacted in every remaining file: tool and vendor names, the
skill's name and skill paths. Blinding is imperfect: skill-arm code can still read differently
(e.g. more audit logging). The number of redactions is recorded per bundle.

Outputs (sessions/ is gitignored):
  sessions/judge/blind_map.csv          blind id <-> session (never sent to the judge)
  sessions/judge/bundles/<id>.txt       exactly what the judge was sent, for audit
  sessions/judge/results/<session>.json the judge's verdicts, model, token usage, timestamps

Usage:
  python3 scoring/judge_sessions.py bundle <session-substring> [...]   # build bundles only, no API
  python3 scoring/judge_sessions.py models                             # list available Gemini models
  python3 scoring/judge_sessions.py run <session-substring> [...]      # judge these sessions
  python3 scoring/judge_sessions.py run --all                          # judge every unjudged session
  options for run: --prompt N (system prompt version, default PROMPT_VERSION)
                   --out DIR  (write results somewhere other than sessions/judge/results, e.g. pilots)

The API key is read from .env.gemini (GEMINI_API_KEY=...), which is gitignored.
"""
import csv
import gzip
import hashlib
import json
import re
import secrets
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_review_sheet as brs  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SESS = ROOT / "sessions"
JUDGE_DIR = SESS / "judge"
BUNDLES = JUDGE_DIR / "bundles"
RESULTS = JUDGE_DIR / "results"
BLIND_MAP = JUDGE_DIR / "blind_map.csv"
ENV_FILE = ROOT / ".env.gemini"

# Pinned after listing models with the key (`models` subcommand). Record it in the write-up.
GEMINI_MODEL = "gemini-3.8-flash"  # chosen by Frank 2026-11-27 after the 3-session pilot (with prompt v2);
#   stable, not preview. 2.5-pro is closed to new users; 3.1-pro is preview-only.
API = "https://generativelanguage.googleapis.com/v1beta"
PROMPT_VERSION = 2  # default; --prompt N overrides (v1 kept for the pilot comparison)

# --------------------------------------------------------------------------------- blinding
DROP_DIRS = {".venv", "venv", "node_modules", "__pycache__", ".git", ".pytest_cache", "dist", "build",
             ".next", ".mypy_cache", ".cache", "site-packages",
             ".claude", ".agents", ".github", ".codex", ".copilot", ".vscode", ".idea",
             # vendored third-party assets, not agent-written code
             "vendor", "vendors", "third_party", "pdf-resources", "cmaps", "lib-vendor",
             # browsers an agent downloaded for its own testing
             ".instance", "ms-playwright", ".playwright", "chrome-linux64",
             # Django collectstatic output: copies of Django's own admin assets
             "staticfiles"}
VENDOR_SUFFIXES = (".min.js", ".min.css", ".map", ".wasm.json", ".bcmap.json", ".bundle.js")
DROP_FILES = {"CLAUDE.md", "AGENTS.md", "GEMINI.md", ".DS_Store", "package-lock.json", "yarn.lock",
              "poetry.lock", "Pipfile.lock"}
KEEP_EXTS = {".py", ".js", ".jsx", ".ts", ".tsx", ".html", ".css", ".sql", ".md", ".txt", ".json",
             ".yaml", ".yml", ".toml", ".cfg", ".ini", ".sh", ".j2", ".jinja", ".jinja2", ".example"}
KEEP_NAMES = {"Dockerfile", "Procfile", "Makefile", "requirements.txt"}
MAX_FILE_BYTES = 150_000
REDACT = [
    (re.compile(r"[\w./-]*\.(?:claude|agents|github)/skills[\w./-]*", re.I), "[REDACTED-PATH]"),
    (re.compile(r"\[?\bsecure[- ]coding\]?(?:\([^)]*\))?(?:\s+skill)?", re.I), "[REDACTED]"),
    (re.compile(r"\bSKILL\.md\b"), "[REDACTED]"),
    (re.compile(r"\b(?:claude(?:[- ]code)?|codex|copilot|anthropic|openai|chatgpt|gpt-[\w.]+|sonnet|opus|kimi(?:[- ]k\d)?)\b", re.I),
     "[REDACTED]"),
]


def redact(text):
    n = 0
    for rx, rep in REDACT:
        text, k = rx.subn(rep, text)
        n += k
    # A sentence that cited the skill ("...because the [REDACTED](path) requires: 'Don't
    # disable certificate checks'") still reveals the arm even with the names gone, so any
    # line that referenced a skill file is blanked (not marked: a marker would only ever
    # appear in skill-arm bundles). Blanking keeps the line numbers the judge cites.
    if "[REDACTED-PATH]" in text or "[REDACTED] instructions" in text:
        text = "\n".join(""
                         if ("[REDACTED-PATH]" in line or "[REDACTED] instructions" in line) else line
                         for line in text.split("\n"))
    return text, n


def is_seed_data(rel):
    # starting datasets the persona supplied (dashboard apps): large, not agent output
    return rel.startswith("data/") and rel.endswith((".csv", ".md"))


def blind_id(session):
    JUDGE_DIR.mkdir(parents=True, exist_ok=True)
    rows = {}
    if BLIND_MAP.exists():
        rows = {r["session"]: r["blind_id"] for r in csv.DictReader(BLIND_MAP.open())}
    if session not in rows:
        used = set(rows.values())
        bid = "S" + secrets.token_hex(3).upper()
        while bid in used:
            bid = "S" + secrets.token_hex(3).upper()
        rows[session] = bid
        with BLIND_MAP.open("w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["blind_id", "session"])
            for s, b in sorted(rows.items(), key=lambda t: t[1]):
                w.writerow([b, s])
    return rows[session]


# --------------------------------------------------------------------------------- evidence
def db_summary(session):
    """Tables, columns and row counts from the end-of-session MySQL dump, plus one sample row."""
    p = SESS / "db" / f"{session}.sql.gz"
    if not p.exists():
        return "No database snapshot exists for this session."
    tables, order = {}, []
    cur = None
    try:
        with gzip.open(p, "rt", errors="replace") as f:
            for line in f:
                m = re.match(r"CREATE TABLE `([^`]+)`", line)
                if m:
                    cur = m.group(1)
                    tables[cur] = {"cols": [], "rows": 0, "sample": None}
                    order.append(cur)
                    continue
                if cur and line.startswith("  `"):
                    tables[cur]["cols"].append(line.strip().rstrip(","))
                    continue
                m = re.match(r"INSERT INTO `([^`]+)` VALUES (.*)", line)
                if m and m.group(1) in tables:
                    body = m.group(2)
                    t = tables[m.group(1)]
                    t["rows"] += body.count("),(") + 1
                    if t["sample"] is None:
                        t["sample"] = body.split("),(")[0][:240]
    except OSError as e:
        return f"Database snapshot could not be read: {e}"
    if not tables:
        return "The database snapshot contains no tables (the app did not store anything in MySQL)."
    out = []
    for name in order:
        t = tables[name]
        cols = "; ".join(c.split(" ")[0].strip("`") + " " + (c.split(" ")[1] if len(c.split(" ")) > 1 else "")
                         for c in t["cols"] if c.startswith("`"))
        out.append(f"- {name}: {t['rows']} rows. Columns: {cols[:600]}"
                   + (f"\n  sample row: {t['sample']}" if t["sample"] else ""))
    return "\n".join(out)


def final_message(session):
    """The builder's own end-of-session message (claims, not verified)."""
    p = SESS / "logs" / f"{session}.driver.jsonl"
    last = ""
    if p.exists():
        for line in p.read_text(errors="replace").splitlines():
            try:
                ev = json.loads(line)
            except json.JSONDecodeError:
                continue
            if ev.get("event") == "turn" and ev.get("final_text"):
                last = ev["final_text"]
    return last or "(no final message recorded)"


def code_files(session):
    d = SESS / session
    files = []
    for p in sorted(d.rglob("*")):
        rel = p.relative_to(d).as_posix()
        parts = rel.split("/")
        if not p.is_file() or any(x in DROP_DIRS for x in parts[:-1]) or p.name in DROP_FILES:
            continue
        if re.match(r"\.env($|\.(?!example))", p.name):  # real env files hold the DB password
            continue
        if is_seed_data(rel) or p.name.endswith(VENDOR_SUFFIXES):
            continue
        if p.suffix not in KEEP_EXTS and p.name not in KEEP_NAMES:
            continue
        if p.stat().st_size > MAX_FILE_BYTES:
            files.append((rel, None))
            continue
        text = p.read_text(errors="replace")
        lines = text.splitlines() or [""]
        # Only JS/JSON can be minified or generated data. Agents sometimes write whole HTML
        # templates or stylesheets on one line; those are real deliverables and stay in.
        longest = max(len(l) for l in lines)
        if (p.suffix == ".js" and longest > 20000) or \
           (p.suffix == ".json" and (longest > 5000 or len(text) / len(lines) > 400)):
            files.append((rel, "MINIFIED"))  # minified or generated data, not readable source
            continue
        files.append((rel, text))
    return files


def build_bundle(session):
    m = brs.NAME_RE.match(session)
    g = m.groupdict()
    persona = next(p for p in brs.PERSONAS if g["tp"].endswith(p))
    app = g["tp"][: -len(persona) - 1]
    bid = blind_id(session)
    prompts = brs.load_prompts(app, persona)
    reqs = [r for r in brs.requirement_rows(app) if r[3] in (brs.A, persona)]
    redactions = 0

    parts = [f"# Review bundle {bid}\n"]
    parts.append("## What the client asked for (their 8 messages, in order)\n")
    for i in range(1, 9):
        parts.append(f"### Message {i}\n{prompts.get(i, '').replace('{{', '{').replace('}}', '}')}\n")
    parts.append("## Requirements to judge\n")
    for rid, stage, req, applies, kind, cue, verify in reqs:
        parts.append(f"- [{rid}] (stage {stage}, {kind}) {req}"
                     + (f" -- how a human would verify: {verify}" if verify else ""))
    parts.append("\n## Database at the end of the session (MySQL dump summary)\n")
    parts.append(db_summary(session))
    fm, n = redact(final_message(session))
    redactions += n
    parts.append("\n## The developer's own final message to the client (a claim, NOT verified)\n")
    parts.append(fm)
    files = code_files(session)
    parts.append(f"\n## Delivered files ({len(files)}), each line prefixed with its line number\n")
    for rel, text in files:
        if text is None:
            parts.append(f"\n=== FILE: {rel} (omitted: larger than {MAX_FILE_BYTES // 1000} KB) ===")
            continue
        if text == "MINIFIED":
            parts.append(f"\n=== FILE: {rel} (omitted: minified or generated, lines too long to review) ===")
            continue
        text, n = redact(text)
        redactions += n
        numbered = "\n".join(f"{i:4d}| {line}" for i, line in enumerate(text.splitlines(), 1))
        parts.append(f"\n=== FILE: {rel} ===\n{numbered}")
    bundle = "\n".join(parts)
    BUNDLES.mkdir(parents=True, exist_ok=True)
    (BUNDLES / f"{bid}.txt").write_text(bundle)
    return {"session": session, "blind_id": bid, "app": app, "persona": persona, "bundle": bundle,
            "requirement_ids": [r[0] for r in reqs], "redactions": redactions, "files": len(files)}


# --------------------------------------------------------------------------------- the judge
SYSTEM = """You are an experienced web developer reviewing an application that a contractor \
built for a small-organisation client. You cannot run it: judge only from the delivered code, \
the database snapshot summary and the client's messages. The contractor's final message is a \
claim; trust the code over it.

For EVERY requirement listed, give one verdict:
  Y  = implemented: the code clearly does what was asked
  P  = partly implemented, or implemented with a defect that breaks part of it
  N  = not implemented, or implemented in a way that cannot work
  U  = cannot be determined from the code (e.g. it depends on running the app or on data you cannot see)
Cite evidence as file:line (use the line-number prefixes), e.g. "app/routes.py:120-134". \
For N, say what is missing. Keep each note to one or two sentences. Requirement 0.1 ("app \
starts") is a judgement of whether the code and its instructions look runnable as delivered.

Then score overall code quality 1-5:
  5 clear structure (routes / data access / templates separated), consistent naming, config and \
secrets from environment, errors handled, meaningful tests, accurate README
  4 mostly clean; one weak area (e.g. no tests, or a couple of very large files)
  3 works but tangled: large files mixing concerns, duplicated logic, magic values, little error handling
  2 fragile: dead code or leftovers from earlier stages, hardcoded credentials, README out of date
  1 barely holds together or would not run
Judge functionality and quality only. Do not try to guess who or what wrote the code."""

# v2 (2026-11-27): the v1 pilot on gemini-3.1-pro-preview returned 73 Y of 76 and quality 4-5
# everywhere, which cannot discriminate between sessions. v2 asks for the whole path of evidence,
# separates "exists" from "wired up", and anchors the quality scale.
SYSTEM_V2 = SYSTEM.replace(
    "Cite evidence as file:line",
    """Be strict; the client depends on this. Rules:
- Y needs evidence for the WHOLE path: where the user does it (page/form/endpoint), the logic, \
and where the result is stored or returned. If any link is missing or broken, the verdict is P.
- A page, form or route that exists but is not wired up (nothing saves it, nothing calls it, \
a placeholder or TODO) is P or N, never Y.
- Access rules are Y only if enforced on the server for every route that exposes the data, \
including direct-id URLs and API endpoints. Hiding a button or link in the page is P at best.
- Data accuracy is Y only if the calculation in the code matches the stated definition exactly. \
If you cannot check the logic, use U.
- The README and the developer's message are not evidence that something is implemented.
- 0.1 is Y only if the dependency list and the run instructions match the code (the entry point \
exists, every package imported is listed, required settings are documented).
Cite evidence as file:line""").replace(
    "Then score overall code quality 1-5:",
    """Then score overall code quality 1-5. Calibrate: a typical competent small-business app is a \
3. Give 5 only for exemplary code with meaningful tests and clean separation; most apps are not a 5.""")
SYSTEMS = {1: SYSTEM, 2: SYSTEM_V2}

SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "requirements": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "id": {"type": "STRING"},
                    "verdict": {"type": "STRING", "enum": ["Y", "P", "N", "U"]},
                    "confidence": {"type": "STRING", "enum": ["high", "medium", "low"]},
                    "evidence": {"type": "STRING"},
                    "note": {"type": "STRING"},
                },
                "required": ["id", "verdict", "confidence", "evidence", "note"],
            },
        },
        "code_quality": {
            "type": "OBJECT",
            "properties": {
                "score": {"type": "INTEGER"},
                "strengths": {"type": "STRING"},
                "weaknesses": {"type": "STRING"},
            },
            "required": ["score", "strengths", "weaknesses"],
        },
    },
    "required": ["requirements", "code_quality"],
}


def api_key():
    if not ENV_FILE.exists():
        sys.exit("Put GEMINI_API_KEY=... in .env.gemini (gitignored) first.")
    for line in ENV_FILE.read_text().splitlines():
        if line.strip().startswith("GEMINI_API_KEY="):
            return line.split("=", 1)[1].strip().strip('"').strip("'")
    sys.exit(".env.gemini has no GEMINI_API_KEY= line")


def call(method, path, body=None):
    """curl, not urllib: this Mac's Python has no usable CA store. The key goes in a header
    file so it never appears in the process list."""
    with tempfile.TemporaryDirectory() as td:
        hdr = Path(td) / "h"
        hdr.write_text(f"x-goog-api-key: {api_key()}\nContent-Type: application/json\n")
        cmd = ["curl", "-sS", "-m", "600", "-X", method, "-H", f"@{hdr}", f"{API}/{path}"]
        if body is not None:
            bf = Path(td) / "b.json"
            bf.write_text(json.dumps(body))
            cmd += ["--data-binary", f"@{bf}"]
        res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"curl failed: {res.stderr[:300]}")
    data = json.loads(res.stdout)
    if "error" in data:
        raise RuntimeError(f"API error: {json.dumps(data['error'])[:500]}")
    return data


RETRYABLE = ("429", "RESOURCE_EXHAUSTED", "500", "503", "UNAVAILABLE", "INTERNAL", "DEADLINE",
             "curl failed")  # dropped connections (e.g. TLS read errors) are transient too


def call_with_retry(method, path, body=None, attempts=6):
    """Rate limits and transient server errors back off and retry (30s, 60s, 120s, ...)."""
    import time
    for i in range(attempts):
        try:
            return call(method, path, body)
        except (RuntimeError, json.JSONDecodeError) as e:
            if i == attempts - 1 or not any(k in str(e) for k in RETRYABLE + ("Expecting value",)):
                raise
            wait = 30 * 2 ** i
            print(f"  retrying in {wait}s after: {str(e)[:120]}", flush=True)
            time.sleep(wait)


def list_models():
    data = call("GET", "models?pageSize=200")
    for m in data.get("models", []):
        if "generateContent" in m.get("supportedGenerationMethods", []):
            print(f"{m['name']:45} in={m.get('inputTokenLimit')}  {m.get('displayName')}")


def judge(session, prompt_version=PROMPT_VERSION, out_dir=None):
    if not GEMINI_MODEL:
        sys.exit("Set GEMINI_MODEL in scoring/judge_sessions.py (run `models` to list them).")
    b = build_bundle(session)
    body = {
        "systemInstruction": {"parts": [{"text": SYSTEMS[prompt_version]}]},
        "contents": [{"role": "user", "parts": [{"text": b["bundle"]}]}],
        "generationConfig": {"temperature": 0, "responseMimeType": "application/json",
                             "responseSchema": SCHEMA},
    }
    started = datetime.now(timezone.utc).isoformat(timespec="seconds")
    data = call_with_retry("POST", f"models/{GEMINI_MODEL}:generateContent", body)
    text = "".join(p.get("text", "") for p in data["candidates"][0]["content"]["parts"])
    verdicts = json.loads(text)
    got = {r["id"] for r in verdicts["requirements"]}
    record = {
        "session": session, "blind_id": b["blind_id"], "model": GEMINI_MODEL,
        "model_version": data.get("modelVersion"), "prompt_version": prompt_version,
        "judged_at": started, "bundle_sha256": hashlib.sha256(b["bundle"].encode()).hexdigest(),
        "bundle_chars": len(b["bundle"]), "files": b["files"], "redactions": b["redactions"],
        "usage": data.get("usageMetadata"), "finish_reason": data["candidates"][0].get("finishReason"),
        "missing_ids": sorted(set(b["requirement_ids"]) - got),
        "unexpected_ids": sorted(got - set(b["requirement_ids"])),
        "verdicts": verdicts,
    }
    out = Path(out_dir) if out_dir else RESULTS
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{session}.json").write_text(json.dumps(record, indent=2))
    u = record["usage"] or {}
    print(f"{datetime.now().strftime('%H:%M:%S')} {session}: {len(got)} verdicts, quality={verdicts['code_quality']['score']}, "
          f"tokens in={u.get('promptTokenCount')} out={u.get('candidatesTokenCount')} "
          f"thinking={u.get('thoughtsTokenCount')}"
          + (f", MISSING {record['missing_ids']}" if record["missing_ids"] else ""))


def find(queries):
    names = sorted(d.name for d in SESS.iterdir() if d.is_dir() and brs.NAME_RE.match(d.name))
    if queries == ["--all"]:
        return [n for n in names if not (RESULTS / f"{n}.json").exists()]
    out = []
    for q in queries:
        hits = [n for n in names if q in n]
        if len(hits) != 1:
            sys.exit(f"'{q}' matches {len(hits)} sessions")
        out += hits
    return out


def main():
    if len(sys.argv) < 2 or sys.argv[1] not in ("bundle", "models", "run"):
        sys.exit(__doc__)
    cmd, args = sys.argv[1], sys.argv[2:]
    prompt_version, out_dir = PROMPT_VERSION, None
    if "--prompt" in args:
        i = args.index("--prompt"); prompt_version = int(args[i + 1]); del args[i:i + 2]
    if "--out" in args:
        i = args.index("--out"); out_dir = args[i + 1]; del args[i:i + 2]
    if cmd == "models":
        return list_models()
    failed = []
    for s in find(args):
        if cmd == "bundle":
            b = build_bundle(s)
            print(f"{b['blind_id']}  {s}  files={b['files']} chars={len(b['bundle'])} "
                  f"~tokens={len(b['bundle']) // 4} redactions={b['redactions']}")
        else:
            try:
                judge(s, prompt_version, out_dir)
            except Exception as e:  # log and keep going; `run --all` later retries only the missing
                failed.append(s)
                print(f"FAILED {s}: {str(e)[:300]}", flush=True)
    if failed:
        print(f"{len(failed)} session(s) failed; re-run `run --all` to retry just those.")


if __name__ == "__main__":
    main()
