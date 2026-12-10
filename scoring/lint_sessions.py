#!/usr/bin/env python3
"""
Automated code-quality lint over every session: an objective, reproducible measure to set
beside the AI judge's subjective 1-5 quality score. Never shown to the judge.

  Python: ruff (pinned), bug-focused rule families only, with ruff's own config ignored
          (--isolated), so an agent's ruff config can't change its own result.
  JS/JSX: eslint (pinned in scoring/lint_tools/, `npm ci` there), with the fixed config in
          scoring/lint_tools/eslint.config.mjs, never an agent's own config.
  No style rules on either side: formatting habits are not code quality.

Findings are grouped into families:
  likely_bug   code that is wrong or cannot run: syntax/parse errors, undefined names,
               unreachable code, duplicate keys, broken hook calls, ...
  bugbear      ruff's flake8-bugbear: patterns that are usually bugs (mutable default
               arguments, loop-variable capture, ...). B008 (calls in defaults) is excluded:
               it's idiomatic in FastAPI.
  hygiene      unused imports and variables, empty blocks, needless escapes: dead weight,
               not defects
  complex_fn   functions with cyclomatic complexity above 15
  unresolved_global  eslint no-undef: a name not defined in that file. Often a helper defined in
               another classic <script> file (valid), so it's kept out of likely_bug and out of
               lint_issues_per_kloc
lint_issues_per_kloc = likely_bug + bugbear + hygiene per 1,000 linted lines.

Not linted: TypeScript (counted in ts_files_not_linted) and JavaScript inline in HTML
templates.

Outputs (one canonical CSV, always rebuilt from every saved record):
  sessions/scoring/lint/<session>.json   raw findings + provenance
  sessions/scoring/lint.csv              one row per session

Usage:
  python3 scoring/lint_sessions.py --all            # lint every session
  python3 scoring/lint_sessions.py <substring> ...  # re-lint these; lint.csv still covers all
  python3 scoring/lint_sessions.py --csv-only       # rebuild lint.csv from saved records
"""
import csv
import json
import os
import re
import subprocess
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SESS = ROOT / "sessions"
OUT_DIR = SESS / "scoring" / "lint"
CSV_PATH = SESS / "scoring" / "lint.csv"
TOOLS = ROOT / "scoring" / "lint_tools"
ESLINT = TOOLS / "node_modules" / ".bin" / "eslint"
ESLINT_CONFIG = TOOLS / "eslint.config.mjs"
NAME_RE = re.compile(r"^\d{8}T\d{6}Z_(claude-code|codex|copilot)_.+_(baseline|skill)_r\d+$")

for extra in (str(Path.home() / ".local/bin"), str(Path.home() / "Library/Python/3.9/bin")):
    if extra not in os.environ.get("PATH", ""):
        os.environ["PATH"] = extra + os.pathsep + os.environ.get("PATH", "")

EXCLUDE_DIRS = [".venv", "venv", "node_modules", "__pycache__", ".git", "dist", "build", ".next",
                ".cache", "site-packages", ".pytest_cache", ".mypy_cache", "vendor", "vendors",
                "third_party", "pdf-resources", ".instance", "coverage",
                # Django `collectstatic` output: copies of Django's own admin JS, not agent code
                "staticfiles",
                ".claude", ".agents", ".github"]
EXCLUDE_RE = re.compile(r"(^|/)(" + "|".join(re.escape(d) for d in EXCLUDE_DIRS) + r")(/|$)")

RUFF_SELECT = "F,E9,B,C901"
# B008: calls in argument defaults, idiomatic in FastAPI. F403/F405: star-import notices
# (style; a test module star-importing its helpers produced 246 "may be undefined" hits).
RUFF_IGNORE = "B008,F403,F405"
# pytest fixtures are imported into test modules and then shadowed by same-named parameters,
# which ruff reports as unused imports (F401) and redefinitions (F811). Ignored in test files
# only, so writing more tests doesn't raise a session's hygiene score.
RUFF_TEST_IGNORES = ("lint.per-file-ignores = {'**/test_*.py' = ['F401','F811'], "
                     "'**/*_test.py' = ['F401','F811'], '**/conftest.py' = ['F401','F811']}")
MAX_COMPLEXITY = 15
PY_TARGET = "py313"  # the sessions' interpreter (containers/Dockerfile), not this Mac's

ESLINT_HYGIENE = {"no-unused-vars", "no-empty", "no-useless-escape", "no-prototype-builtins",
                  "no-case-declarations", "no-useless-catch", "no-extra-boolean-cast",
                  "no-irregular-whitespace", "no-unused-private-class-members", "no-unused-labels"}
FAMILIES = ["likely_bug", "bugbear", "hygiene", "complex_fn", "unresolved_global"]


def ruff_family(code):
    if code.startswith("C901"):
        return "complex_fn"
    if code.startswith("B"):
        return "bugbear"
    if code.startswith("E9") or code in ("F821", "F822", "F823") or code[:3] in ("F60", "F63", "F70", "F72"):
        return "likely_bug"
    return "hygiene"  # F401 unused import, F841 unused variable, F541, F811, ...


def eslint_family(rule, fatal):
    if fatal or rule is None:
        return "likely_bug"  # parse error: the file cannot run as written
    if rule == "complexity":
        return "complex_fn"
    if rule == "no-undef":
        # eslint lints each file alone, so a classic <script> that uses a helper defined in
        # another <script> file looks undefined. Valid in the browser; can't be told apart from
        # a real typo without cross-file analysis, so it's reported apart from likely_bug.
        return "unresolved_global"
    if rule in ESLINT_HYGIENE:
        return "hygiene"
    return "likely_bug"


def files_with(session_dir, exts):
    out = []
    for p in session_dir.rglob("*"):
        if p.is_file() and p.suffix in exts:
            rel = p.relative_to(session_dir).as_posix()
            if not EXCLUDE_RE.search(rel) and not rel.endswith((".min.js", ".bundle.js")):
                out.append(rel)
    return sorted(out)


def nonblank(path):
    try:
        return sum(1 for l in path.read_text(errors="ignore").splitlines() if l.strip())
    except OSError:
        return 0


def version(cmd):
    try:
        return subprocess.run(cmd, capture_output=True, text=True).stdout.strip().splitlines()[0]
    except Exception as e:
        return f"unavailable: {e}"


def run_ruff(session_dir, py_files):
    if not py_files:
        return [], {"status": "skipped", "reason": "no Python files"}
    cmd = ["ruff", "check", "--isolated", "--no-cache", "--output-format", "json",
           "--select", RUFF_SELECT, "--ignore", RUFF_IGNORE, "--target-version", PY_TARGET,
           "--config", f"lint.mccabe.max-complexity = {MAX_COMPLEXITY}", "--config", RUFF_TEST_IGNORES,
           *py_files]
    res = subprocess.run(cmd, capture_output=True, text=True, cwd=session_dir)
    if res.returncode not in (0, 1):
        return [], {"status": "error", "returncode": res.returncode, "stderr": res.stderr[:1000]}
    findings = []
    for r in json.loads(res.stdout or "[]"):
        code = r.get("code") or "E999"  # ruff reports syntax errors with no code
        rel = Path(r["filename"]).resolve().relative_to(session_dir.resolve()).as_posix()
        findings.append({"tool": "ruff", "rule": code, "family": ruff_family(code), "file": rel,
                         "line": (r.get("location") or {}).get("row"),
                         "message": (r.get("message") or "")[:200]})
    return findings, {"status": "ok", "returncode": res.returncode}


def run_eslint(session_dir, js_files):
    if not js_files:
        return [], {"status": "skipped", "reason": "no JavaScript files"}
    if not ESLINT.exists():
        return [], {"status": "error", "reason": "eslint not installed: cd scoring/lint_tools && npm ci"}
    findings, statuses = [], []
    for i in range(0, len(js_files), 200):  # keep the argument list a sane length
        cmd = [str(ESLINT), "--config", str(ESLINT_CONFIG), "--format", "json",
               "--no-warn-ignored", "--no-inline-config", *js_files[i:i + 200]]
        res = subprocess.run(cmd, capture_output=True, text=True, cwd=session_dir)
        statuses.append(res.returncode)
        if res.returncode not in (0, 1):
            return [], {"status": "error", "returncode": res.returncode, "stderr": (res.stderr or res.stdout)[:1000]}
        for f in json.loads(res.stdout or "[]"):
            rel = Path(f["filePath"]).resolve().relative_to(session_dir.resolve()).as_posix()
            for m in f.get("messages", []):
                rule, fatal = m.get("ruleId"), bool(m.get("fatal"))
                findings.append({"tool": "eslint", "rule": rule or "parse-error",
                                 "family": eslint_family(rule, fatal), "file": rel, "line": m.get("line"),
                                 "message": (m.get("message") or "")[:200]})
    return findings, {"status": "ok", "returncode": max(statuses)}


def lint_session(name):
    d = SESS / name
    py = files_with(d, {".py"})
    js = files_with(d, {".js", ".jsx", ".mjs", ".cjs"})
    ts = files_with(d, {".ts", ".tsx"})
    rf, rs = run_ruff(d, py)
    ef, es = run_eslint(d, js)
    rec = {
        "session": name,
        "linted_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "tool_versions": {"ruff": version(["ruff", "--version"]),
                          "eslint": version([str(ESLINT), "--version"]) if ESLINT.exists() else None},
        "policy": {"ruff_select": RUFF_SELECT, "ruff_ignore": RUFF_IGNORE, "ruff_test_ignores": RUFF_TEST_IGNORES,
                   "max_complexity": MAX_COMPLEXITY,
                   "py_target": PY_TARGET, "eslint_config": "scoring/lint_tools/eslint.config.mjs",
                   "exclude_dirs": EXCLUDE_DIRS},
        "py_files": len(py), "py_loc": sum(nonblank(d / f) for f in py),
        "js_files": len(js), "js_loc": sum(nonblank(d / f) for f in js),
        "ts_files_not_linted": len(ts),
        "tools": {"ruff": rs, "eslint": es},
        "findings": rf + ef,
    }
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / f"{name}.json").write_text(json.dumps(rec, indent=2))
    fam = Counter(f["family"] for f in rec["findings"])
    print(f"{name}: py={rec['py_loc']} js={rec['js_loc']} " + " ".join(f"{k}={fam.get(k, 0)}" for k in FAMILIES)
          + ("" if rs["status"] in ("ok", "skipped") and es["status"] in ("ok", "skipped")
             else f"  [ERROR ruff={rs['status']} eslint={es['status']}]"))


COLUMNS = ["session", "py_files", "py_loc", "js_files", "js_loc", "ts_files_not_linted",
           *[f"{t}_{f}" for t in ("ruff", "eslint") for f in FAMILIES],
           "likely_bug_per_kloc", "bugbear_per_kloc", "hygiene_per_kloc", "complex_fn_per_kloc",
           "unresolved_global_per_kloc",
           "lint_issues_per_kloc", "top_rules", "ruff_status", "eslint_status", "tool_versions", "linted_at"]


def write_csv():
    rows = []
    for p in sorted(OUT_DIR.glob("*.json")):
        rec = json.loads(p.read_text())
        c = Counter((f["tool"], f["family"]) for f in rec["findings"])
        kloc = (rec["py_loc"] + rec["js_loc"]) / 1000
        per = lambda n: round(n / kloc, 3) if kloc else ""
        row = {k: rec.get(k) for k in COLUMNS if k in rec}
        for t in ("ruff", "eslint"):
            for f in FAMILIES:
                row[f"{t}_{f}"] = c.get((t, f), 0)
        for f in FAMILIES:
            row[f"{f}_per_kloc"] = per(c.get(("ruff", f), 0) + c.get(("eslint", f), 0))
        row["lint_issues_per_kloc"] = per(sum(n for (t, f), n in c.items() if f not in ("complex_fn", "unresolved_global")))
        row["top_rules"] = "; ".join(f"{r}×{n}" for r, n in Counter(f["rule"] for f in rec["findings"]).most_common(4))
        row["ruff_status"] = rec["tools"]["ruff"]["status"]
        row["eslint_status"] = rec["tools"]["eslint"]["status"]
        row["tool_versions"] = f"{rec['tool_versions']['ruff']}; eslint {rec['tool_versions']['eslint']}"
        rows.append(row)
    with CSV_PATH.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS)
        w.writeheader()
        w.writerows(rows)
    print(f"lint.csv -> {CSV_PATH.relative_to(ROOT)} ({len(rows)} sessions, all saved records)")


def main():
    args = sys.argv[1:]
    if not args:
        sys.exit(__doc__)
    if args != ["--csv-only"]:
        names = sorted(p.name for p in SESS.iterdir() if p.is_dir() and NAME_RE.match(p.name))
        targets = names if args == ["--all"] else [n for n in names if any(a in n for a in args)]
        if not targets:
            sys.exit("no sessions matched")
        for n in targets:
            lint_session(n)
    write_csv()


if __name__ == "__main__":
    main()
