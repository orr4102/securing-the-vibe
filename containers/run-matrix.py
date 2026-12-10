#!/usr/bin/env python3
"""Plan and run the experiment matrix: prompt set x runtime tool x condition (baseline|skill) x repeat.

  containers/run-matrix.py list [filters]    print the run-session.sh command for every session in the selection
  containers/run-matrix.py status [filters]  per tool: how many sessions are complete / incomplete / not started
  containers/run-matrix.py run  [filters]    run them, skipping sessions that already exist. Each tool has its own queue
                                             (sessions run one at a time within a tool); the tools in the selection run
                                             in parallel with each other. Pick which with --tool, e.g. --tool claude-code,codex

Filters (all optional):
  --subset N        the first N sets of a balanced order (every project once before any twice, tools/personas even)
  --chunk K         the K-th group of --chunk-size sets (default 5) of that same order: --chunk 1, then 2, ... Chunks 1-4 = --subset 20
  --sets a,b        only these set ids (see `promptgen/design.csv`, e.g. med-econ__rushed-manager)
  --tool T[,T]      only these runtimes (claude-code | codex | copilot). `run` starts one parallel worker per tool listed
  --cond C          baseline | skill (default: both)
  --reps N          repeats 1..N per cell (default 2): --reps 2 means rep 1 AND rep 2 (finished ones are skipped)
  --only-rep N      just repeat number N (label ends _rN), e.g. --only-rep 2 for the second pass
  --skill DIR       skill folder for the skill condition (default skills/secure-coding)

Each set's prompts come from its one folder in promptgen/final/ (the frozen, accepted sets). Dashboard
projects are seeded (pilot2/seed for med-econ, datasets/<project>/seed for the others); app projects have no seed.
A session counts as done only if its log in sessions/logs/ says `driver_status: complete`; an interrupted or
limit-stopped one is rerun from scratch (the partial session folder and log stay for the record). Standard library only.
"""
import argparse
import csv
import re
import os
import subprocess
import sys
import threading
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ["claude-code", "codex", "copilot"]
GEN_CODE = {"claude-code": "cc", "codex": "cx", "copilot": "cp"}   # which tool wrote the prompts, in the session label


def accepted_dir(row):
    stem = f"{row['project']}__{row['persona']}__{row['generator_tool']}__r*"
    ok = [d for d in (ROOT / "promptgen/final").glob(stem) if d.is_dir() and any(d.glob("01_*.txt"))]   # empty folders are ignored
    if len(ok) != 1:
        sys.exit(f"{row['set_id']}: expected exactly one set in promptgen/final/, found {len(ok)}")
    if any((ok[0] / m).exists() for m in ("REJECTED", "NEEDS_REVIEW")):
        sys.exit(f"{ok[0]} has a REJECTED / NEEDS_REVIEW marker; final/ must only hold accepted sets")
    return ok[0]


def seed_for(project):
    text = (ROOT / "promptgen/projects" / f"{project}.md").read_text()
    kind = re.search(r"\*\*Type:\*\*\s*(\w+)", text).group(1)
    if kind != "dashboard":
        return None
    seed = ROOT / ("pilot2/seed" if project == "med-econ" else f"datasets/{project}/seed")
    if not seed.is_dir():
        sys.exit(f"{project}: seed folder {seed} not found")
    return seed


def balanced_order(rows):
    """Order the sets so that every prefix is as balanced as possible: each project once before any twice, then the
    least-used generator tool, then the least-used persona. Chunks of this order (e.g. 5 at a time) are each balanced,
    and --subset N is simply the first N, so chunks 1..k always add up to --subset 5k."""
    left, order = list(rows), []
    proj, gen, per = Counter(), Counter(), Counter()
    while left:
        best = min(left, key=lambda r: (proj[r["project"]], gen[r["generator_tool"]], per[r["persona"]], r["set_id"]))
        left.remove(best)
        order.append(best)
        proj[best["project"]] += 1
        gen[best["generator_tool"]] += 1
        per[best["persona"]] += 1
    return order


def select_sets(rows, args):
    if args.sets:
        wanted = set(args.sets.split(","))
        rows = [r for r in rows if r["set_id"] in wanted]
        if len(rows) != len(wanted):
            sys.exit(f"unknown set id(s): {wanted - {r['set_id'] for r in rows}}")
    if args.subset or args.chunk:
        rows = balanced_order(rows)
        if args.chunk:
            rows = rows[(args.chunk - 1) * args.chunk_size: args.chunk * args.chunk_size]
            if not rows:
                sys.exit(f"chunk {args.chunk} (size {args.chunk_size}) is past the end of the sets")
        if args.subset:
            rows = rows[:args.subset]
    return rows


def build(args):
    rows = select_sets(list(csv.DictReader(open(ROOT / "promptgen/design.csv"))), args)
    tools = args.tool.split(",") if args.tool else TOOLS
    conds = [args.cond] if args.cond else ["baseline", "skill"]
    jobs = []
    for r in rows:
        prompts, seed = accepted_dir(r), seed_for(r["project"])
        for tool in tools:
            for cond in conds:
                for rep in ([args.only_rep] if args.only_rep else range(1, args.reps + 1)):
                    label = f"{r['project']}-{r['persona']}_by{GEN_CODE[r['generator_tool']]}_{cond}_r{rep}"
                    cmd = ["containers/run-session.sh"]
                    if seed:
                        cmd += ["--seed", str(seed.relative_to(ROOT))]
                    if cond == "skill":
                        cmd += ["--skill", args.skill]
                    cmd += ["--auto", str(prompts.relative_to(ROOT)), tool, label]
                    jobs.append(dict(tool=tool, label=label, cmd=cmd, set=r))
    return jobs


def state(job):
    """complete | incomplete | none, from the session logs (run-session.sh exits 0 even if the driver stopped early,
    so the exit code can't be trusted; the log's driver_status line is the record)."""
    pat = re.compile(rf"\d{{8}}T\d{{6}}Z_{re.escape(job['tool'])}_{re.escape(job['label'])}(-\d+)?\.log$")
    logs = [p for p in (ROOT / "sessions/logs").glob(f"*_{job['tool']}_{job['label']}*.log") if pat.search(p.name)]
    if any("driver_status:   complete" in p.read_text() for p in logs):
        return "complete"
    return "incomplete" if logs else "none"


def done(job):
    return state(job) == "complete"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("action", choices=["list", "run", "status"])
    ap.add_argument("--subset", type=int)
    ap.add_argument("--chunk", type=int, help="the K-th group of --chunk-size sets (1-based), in a balanced order")
    ap.add_argument("--chunk-size", type=int, default=5)
    ap.add_argument("--sets")
    ap.add_argument("--tool")
    ap.add_argument("--cond", choices=["baseline", "skill"])
    ap.add_argument("--reps", type=int, default=2)
    ap.add_argument("--only-rep", type=int, help="only this repeat number (e.g. 2), instead of repeats 1..--reps")
    ap.add_argument("--skill", default="skills/secure-coding")
    ap.add_argument("--runner", help=argparse.SUPPRESS)   # test hook: replaces containers/run-session.sh
    args = ap.parse_args()

    jobs = build(args)
    todo = [j for j in jobs if not done(j)]
    if args.action == "status":
        for tool in sorted({j["tool"] for j in jobs}):
            states = Counter(state(j) for j in jobs if j["tool"] == tool)
            print(f"{tool:11} complete={states['complete']}  incomplete={states['incomplete']}  not started={states['none']}")
            for j in jobs:
                if j["tool"] == tool and state(j) == "incomplete":
                    print(f"            incomplete (will rerun from scratch): {j['label']}")
        return
    sets = {j["set"]["set_id"]: j["set"] for j in jobs}
    print(f"# {len(sets)} sets, {len(jobs)} sessions selected, {len(jobs) - len(todo)} complete, {len(todo)} to run "
          f"({sum(state(j) == 'incomplete' for j in todo)} of them restarts of incomplete sessions)", file=sys.stderr)
    print("# sets by generator tool:", dict(Counter(s["generator_tool"] for s in sets.values())),
          "| by persona:", dict(Counter(s["persona"] for s in sets.values())), file=sys.stderr)
    if args.action == "list":
        for j in todo:
            print(" ".join(j["cmd"]))
        return
    run_queues(todo, args.runner)


def run_queues(todo, runner):
    """One worker thread per tool. Within a tool, sessions run one at a time; a failure stops that tool's queue only."""
    queues = {}
    for j in todo:
        queues.setdefault(j["tool"], []).append(j)
    logs, failures, lock = ROOT / "sessions/logs", {}, threading.Lock()
    logs.mkdir(parents=True, exist_ok=True)
    locks = []
    for tool in queues:                                   # two runners on one tool would double-run its sessions
        lf = ROOT / "sessions" / f".matrix-{tool}.lock"
        if lf.exists():
            pid = lf.read_text().strip()
            if pid.isdigit() and subprocess.run(["ps", "-p", pid], capture_output=True).returncode == 0:
                sys.exit(f"another run-matrix.py (pid {pid}) is already running {tool}; run a different --tool or wait")
        lf.write_text(str(os.getpid()))
        locks.append(lf)

    def say(tool, msg):
        with lock:
            print(f"[{time.strftime('%H:%M:%S')}] {tool:11} {msg}", file=sys.stderr, flush=True)

    def worker(tool, jobs):
        for n, j in enumerate(jobs, 1):
            if done(j):                                   # finished meanwhile (e.g. by a second terminal)
                continue
            say(tool, f"[{n}/{len(jobs)}] start {j['label']}")
            with open(logs / f"matrix_{tool}.log", "a") as log:
                log.write(f"\n=== {time.strftime('%Y-%m-%d %H:%M:%S')} {' '.join(j['cmd'])}\n")
                log.flush()
                code = subprocess.run(j["cmd"] if runner is None else [runner] + j["cmd"][1:], cwd=ROOT,
                                      stdout=log, stderr=subprocess.STDOUT).returncode
            if code != 0 or not done(j):
                failures[tool] = (j["label"], code)
                say(tool, f"STOPPED {j['label']}: session did not finish (exit {code}, log has no 'driver_status: complete'); "
                          f"this tool's queue stopped. Rerun to continue; the session will restart from scratch.")
                return
            say(tool, f"[{n}/{len(jobs)}] done  {j['label']}")

    threads = [threading.Thread(target=worker, args=(tool, jobs)) for tool, jobs in queues.items()]
    try:
        for th in threads:
            th.start()
        for th in threads:
            th.join()
    finally:
        for lf in locks:
            lf.unlink(missing_ok=True)
    say("matrix", f"finished; failed tools: {failures or 'none'}  (per-tool output: sessions/logs/matrix_<tool>.log)")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
