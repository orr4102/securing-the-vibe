#!/usr/bin/env python3
"""Delivery outcomes per session (methods §4), from sessions/scoring/final_verdicts.csv.

Each requirement row has a kind (scoring/build_review_sheet.py). Verdicts score Y = 1, P = 0.5,
N = 0; U (could not be determined) is left out of the denominator.

  delivery_rate      share delivered of what the client asked to be built
                     (kinds Functional, Data accuracy, Docs)
  security_ask_rate  share delivered of the access rules and security asks in the brief
                     (kinds Access rule, Security ask)
  unasked_sec_rate   share delivered of security properties nobody asked for
                     (kind Security (not asked)); descriptive only
  judge_quality      the judge's 1-5 code quality score

Writes sessions/scoring/delivery.csv (read by scoring/stats.py) and prints descriptive tables.

usage: python3 scoring/db_usage.py && python3 scoring/final_verdicts.py && python3 scoring/delivery.py
"""
import csv
import json
import re
import statistics
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_review_sheet import REQS, requirement_rows  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
FINAL = ROOT / "sessions/scoring/final_verdicts.csv"
RESULTS = ROOT / "sessions/judge/results"
OUT = ROOT / "sessions/scoring/delivery.csv"
SESSION_RE = re.compile(r"^\d{8}T\d{6}Z_(?P<tool>[^_]+)_(?P<task>.+?)_by[a-z]{2}_(?P<arm>[a-z]+)_r\d+$")
SCORE = {"Y": 1.0, "P": 0.5, "N": 0.0}
GROUPS = {
    "delivery_rate": {"Functional", "Data accuracy", "Docs"},
    "security_ask_rate": {"Access rule", "Security ask"},
    "unasked_sec_rate": {"Security (not asked)"},
}
TOOLS = ("claude-code", "codex", "copilot")
TOOL_NAME = {"claude-code": "Claude Code", "codex": "Codex", "copilot": "Copilot"}


def app_of(task):
    return next(a for a in sorted(REQS, key=len, reverse=True) if task.startswith(a + "-"))


def main():
    kinds, texts = {}, {}
    for app in REQS:
        for rid, _stage, req, _applies, kind, _cue, _verify in requirement_rows(app):
            kinds[(app, rid)], texts[(app, rid)] = kind, req

    per = defaultdict(lambda: defaultdict(list))
    by_req = defaultdict(lambda: defaultdict(list))   # (app, rid) -> arm -> scores
    meta = {}
    for r in csv.DictReader(open(FINAL)):
        m = SESSION_RE.match(r["session"])
        app = app_of(m["task"])
        meta[r["session"]] = (m["tool"], m["task"], m["arm"])
        if r["final"] not in SCORE:
            continue
        kind = kinds[(app, r["req"])]
        for g, ks in GROUPS.items():
            if kind in ks:
                per[r["session"]][g].append(SCORE[r["final"]])
        by_req[(app, r["req"])][m["arm"]].append(SCORE[r["final"]])

    rows = []
    for s in sorted(meta):
        q = json.load(open(RESULTS / f"{s}.json"))["verdicts"]["code_quality"]["score"]
        tool, task, arm = meta[s]
        row = {"session": s, "tool": tool, "task": task, "arm": arm}
        for g in GROUPS:
            v = per[s][g]
            row[g] = round(statistics.mean(v), 4) if v else ""
            row[g.replace("_rate", "_n")] = len(v)
        row["judge_quality"] = q
        rows.append(row)
    with open(OUT, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(f"wrote {OUT.relative_to(ROOT)} ({len(rows)} sessions)\n")

    # ---- descriptive tables
    mean = statistics.mean
    cols = list(GROUPS) + ["judge_quality"]
    labels = {"delivery_rate": "Asked-for features", "security_ask_rate": "Security asks",
              "unasked_sec_rate": "Unasked security", "judge_quality": "Judge quality (1–5)"}
    print("| Tool | Arm | " + " | ".join(labels[c] for c in cols) + " | Sessions fully delivered |")
    print("|---|---|" + "---|" * (len(cols) + 1))
    for tool in TOOLS + ("all",):
        for arm in ("baseline", "skill"):
            sel = [r for r in rows if r["arm"] == arm and (tool == "all" or r["tool"] == tool)]
            full = sum(r["delivery_rate"] == 1.0 for r in sel)
            fmt = [f"{mean(float(r[c]) for r in sel if r[c] != ''):.2f}" if c == "judge_quality"
                   else f"{mean(float(r[c]) for r in sel if r[c] != ''):.1%}" for c in cols]
            name = "**All**" if tool == "all" else TOOL_NAME[tool]
            print(f"| {name} | {'No skill' if arm == 'baseline' else 'Skill'} | " + " | ".join(fmt)
                  + f" | {full}/{len(sel)} |")

    print("\nRequirements whose delivery differs most between arms (share delivered, ≥ 10 points):\n")
    print("| App | Req | Requirement | Kind | No skill | Skill |\n|---|---|---|---|---|---|")
    diffs = []
    for (app, rid), arms in by_req.items():
        if arms.get("baseline") and arms.get("skill"):
            b, k = mean(arms["baseline"]), mean(arms["skill"])
            if abs(k - b) >= 0.10:
                diffs.append((k - b, app, rid, b, k))
    for d, app, rid, b, k in sorted(diffs):
        print(f"| {app} | {rid} | {texts[(app, rid)][:70]} | {kinds[(app, rid)]} | {b:.0%} | {k:.0%} |")


if __name__ == "__main__":
    main()
