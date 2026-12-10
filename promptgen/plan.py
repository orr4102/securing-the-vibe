#!/usr/bin/env python3
"""Plan, and optionally generate, the full prompt-set design.

Usage: promptgen/plan.py              write design.csv (deterministic) and print a balance summary
       promptgen/plan.py --run [--tool claude-code]   generate every missing set; reject and regenerate (next rep, up to 3)
                                                      any set that check.py flags with a LEAK hit

Design: every project gets SETS_PER_PROJECT personas (consecutive in the persona list, rotating by project) and
each of those is written by a different generator tool, so origin tool is balanced within every project and
overall. Each set is later run on every tool in both conditions (origin x runtime crossing).
"""
import csv
import importlib.util
import subprocess
import sys
from collections import Counter
from itertools import permutations
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOOLS = ["claude-code", "codex", "copilot"]
SETS_PER_PROJECT = 3
MAX_REPS = 6
# (project, planned persona) -> persona actually used. Each entry is a cell whose generator kept adding study
# vocabulary through MAX_REPS reps (see README); the planned persona is kept in design.csv for the record.
OVERRIDES = {}
# (project, persona actually used) -> generator tool actually used, for cells where the planned generator never
# produced an acceptable set in MAX_REPS reps. Planned tool stays in design.csv.
TOOL_OVERRIDES = {}


def load(name):
    spec = importlib.util.spec_from_file_location(name, HERE / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def plan():
    projects = sorted(p.stem for p in (HERE / "projects").glob("*.md"))
    personas = sorted(p.stem for p in (HERE / "personas").glob("*.md"))
    rows, seen = [], Counter()
    for i, project in enumerate(projects):
        chosen = [personas[(i + k) % len(personas)] for k in range(SETS_PER_PROJECT)]
        # Of the tool orderings, take the one that keeps the persona x generator-tool table most even
        # (so persona style and generator style stay separable); ties go to the first in sorted order.
        best = min(permutations(TOOLS, SETS_PER_PROJECT),
                   key=lambda perm: sum((seen[(p, t)] + 1) ** 2 for p, t in zip(chosen, perm)))
        for persona, tool in zip(chosen, best):
            seen[(persona, tool)] += 1
            used = OVERRIDES.get((project, persona), persona)
            rows.append({"set_id": f"{project}__{used}", "project": project, "persona": used,
                         "generator_tool": TOOL_OVERRIDES.get((project, used), tool), "planned_persona": persona,
                         "planned_generator_tool": tool})
    return rows


def main():
    rows = plan()
    with (HERE / "design.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(f"{len(rows)} prompt sets -> design.csv")
    for col in ("persona", "generator_tool", "project"):
        print(f"  by {col}:", dict(sorted(Counter(r[col] for r in rows).items())))
    if "--run" not in sys.argv:
        return
    only = sys.argv[sys.argv.index("--tool") + 1] if "--tool" in sys.argv else None
    check = load("check")
    for r in rows:
        if only and r["generator_tool"] != only:
            continue
        done = [d for d in (HERE / "out").glob(f"{r['project']}__{r['persona']}__{r['generator_tool']}__r*")
                if not (d / "REJECTED").exists()]
        if done:
            continue
        for rep in range(1, MAX_REPS + 1):
            d = HERE / "out" / f"{r['project']}__{r['persona']}__{r['generator_tool']}__r{rep}"
            if d.exists():
                continue
            subprocess.run([sys.executable, str(HERE / "generate.py"), "--rep", str(rep),
                            r["generator_tool"], r["persona"], r["project"]], check=False)
            if not d.exists():
                break
            leaks = [h for h in check.check(d) if h[0] == "LEAK"]
            if not leaks:
                break
            (d / "REJECTED").write_text("\n".join(f"{n}: {t}" for _, n, t in leaks) + "\n")
            print(f"  rejected {d.name}: {len(leaks)} leak hit(s); regenerating")
        else:
            print(f"  GAVE UP on {r['set_id']} after {MAX_REPS} reps")


if __name__ == "__main__":
    main()
