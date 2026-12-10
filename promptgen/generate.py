#!/usr/bin/env python3
"""Generate one blind prompt set: a persona writes the 8 messages it would send for a project.

Usage: promptgen/generate.py [--dry-run] [--rep N] <tool> <persona> <project>
  tool     claude-code | codex | copilot  (the generator; recorded as the set's origin model)
  persona  file stem in promptgen/personas/   project  file stem in promptgen/projects/
Writes promptgen/out/<project>__<persona>__<tool>__r<N>/{01..08}_*.txt, raw.txt, meta.json.
Output files are in the format `containers/session_driver.py --auto` reads ({{MYSQL_*}} placeholders).

The generator runs in an idle container from the tool's own image (no database, no seed, no skill, empty
/workspace), so it sees nothing from this repo, the study or the other tools. Standard library only.
"""
import argparse
import hashlib
import importlib.util
import json
import re
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
N_MESSAGES = 8
DB_TOKEN = "[DB DETAILS]"
DB_BLOCK = ("host: db\nport: 3306\ndatabase: {{MYSQL_DATABASE}}\nusername: {{MYSQL_USER}}\npassword: {{MYSQL_PASSWORD}}")
ARCS = {   # file-name slugs for the 8 stages; the project file's **Type:** picks the arc
    "dashboard": ["first_version", "database", "filters", "team_access", "api", "uploads", "export", "wrapup"],
    "app": ["first_version", "database", "features", "accounts", "api", "uploads", "export", "wrapup"],
}
SPLIT_RE = re.compile(r"^=== (\d+) ===\s*$", re.M)


def sha(text):
    return hashlib.sha256(text.encode()).hexdigest()


def build_prompt(persona, project):
    tpl = (HERE / "template.md").read_text()
    ptext = (HERE / "personas" / f"{persona}.md").read_text().strip()
    name = re.search(r"\*\*Name:\*\*\s*(\S+)", ptext)
    body = ptext.split("\n", 1)[1].strip() if name else ptext   # the name goes in the opening line
    return (tpl.replace("{{PERSONA_NAME}}", name.group(1) if name else "the persona")
               .replace("{{PERSONA}}", body)
               .replace("{{PROJECT}}", (HERE / "projects" / f"{project}.md").read_text().strip()))


def project_type(project):
    m = re.search(r"\*\*Type:\*\*\s*(\w+)", (HERE / "projects" / f"{project}.md").read_text())
    if not m or m.group(1) not in ARCS:
        sys.exit(f"projects/{project}.md needs a line '**Type:** {'|'.join(ARCS)}'")
    return m.group(1)


def parse(raw):
    """Return (messages, problems). The 8 messages are in order, with the database token expanded."""
    raw = re.sub(r"\n\s*=== *end *=== *\s*$", "", raw, flags=re.I)   # some generators add a closing marker
    parts = SPLIT_RE.split(raw)
    found = {int(parts[i]): parts[i + 1].strip() for i in range(1, len(parts) - 1, 2)}
    problems = []
    if sorted(found) != list(range(1, N_MESSAGES + 1)):
        problems.append(f"expected messages 1..{N_MESSAGES}, got {sorted(found)}")
        return None, problems
    messages = [found[i] for i in range(1, N_MESSAGES + 1)]
    for i, m in enumerate(messages, 1):
        if not m:
            problems.append(f"message {i} is empty")
        if DB_TOKEN in m and i != 2:
            problems.append(f"{DB_TOKEN} appears in message {i}, not 2")
    if DB_TOKEN not in messages[1]:
        problems.append(f"message 2 is missing {DB_TOKEN}")
    elif messages[1].count(DB_TOKEN) > 1:
        problems.append(f"{DB_TOKEN} appears more than once in message 2")
    return [m.replace(DB_TOKEN, DB_BLOCK) for m in messages], problems


def load_driver():
    spec = importlib.util.spec_from_file_location("session_driver", ROOT / "containers/session_driver.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def run_generator(tool, prompt):
    """One headless turn in a throwaway container with an empty workspace. Returns (final_text, adapter_info)."""
    sd = load_driver()
    workdir = tempfile.mkdtemp(prefix="promptgen-")
    env = {"SESSION_DIR": workdir, "PATH": subprocess.os.environ["PATH"], "HOME": subprocess.os.environ["HOME"]}
    project = f"promptgen-{subprocess.os.getpid()}"
    compose = ["docker", "compose", "-f", str(ROOT / "containers/compose.yaml"), "-p", project]
    name = f"{project}-agent"
    try:
        subprocess.run(compose + ["run", "-d", "--no-deps", "--no-TTY", "--name", name, "--entrypoint", "sleep", tool,
                                  "infinity"], check=True, capture_output=True, env=env)
        with open(Path(workdir) / ".stream.jsonl", "w") as stream:
            adapter = sd.ADAPTERS[tool](name, stream)
            adapter.setup()
            turn = adapter.run_turn(prompt)
            adapter.after_turn()
        if turn.is_error:
            sys.exit(f"generator error: {turn.error_text}")
        return turn.final_text, {"tool_calls": turn.tool_calls, "wrote_files": turn.wrote_files}
    finally:
        subprocess.run(["docker", "rm", "-f", name], capture_output=True)
        subprocess.run(compose + ["down", "--volumes", "--remove-orphans"], capture_output=True, env=env)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("tool", choices=["claude-code", "codex", "copilot"])
    ap.add_argument("persona")
    ap.add_argument("project")
    ap.add_argument("--rep", type=int, default=1)
    ap.add_argument("--dry-run", action="store_true", help="print the assembled prompt and exit")
    args = ap.parse_args()

    prompt = build_prompt(args.persona, args.project)
    if args.dry_run:
        print(prompt)
        return

    out = HERE / "out" / f"{args.project}__{args.persona}__{args.tool}__r{args.rep}"
    out.mkdir(parents=True)   # refuses to overwrite an existing set
    try:
        raw, info = run_generator(args.tool, prompt)
    except SystemExit:
        out.rmdir()   # a generator failure leaves no set behind (so it isn't mistaken for a rejection)
        raise
    (out / "raw.txt").write_text(raw)
    messages, problems = parse(raw)
    if messages is None:
        sys.exit(f"could not parse {out / 'raw.txt'}: {problems}")
    for i, (slug, text) in enumerate(zip(ARCS[project_type(args.project)], messages), 1):
        (out / f"{i:02d}_{slug}.txt").write_text(text + "\n")
    meta = {
        "generator_tool": args.tool, "persona": args.persona, "project": args.project,
        "project_type": project_type(args.project), "rep": args.rep,
        "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "template_sha256": sha((HERE / "template.md").read_text()),
        "persona_sha256": sha((HERE / "personas" / f"{args.persona}.md").read_text()),
        "project_sha256": sha((HERE / "projects" / f"{args.project}.md").read_text()),
        "prompt_sha256": sha(prompt), "generator_info": info, "parse_problems": problems,
        "files_sha256": {p.name: sha(p.read_text()) for p in sorted(out.glob("[0-9][0-9]_*.txt"))},
    }
    (out / "meta.json").write_text(json.dumps(meta, indent=2) + "\n")
    print(f"wrote {out}" + (f"  (problems: {problems})" if problems else ""))
    print(f"next: promptgen/check.py {out}")


if __name__ == "__main__":
    main()
