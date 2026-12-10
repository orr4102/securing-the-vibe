#!/usr/bin/env python3
"""Final requirement verdicts for all sessions: the AI judge's, with two documented corrections.

Calibration (sessions/calibration/agreement_report.md) showed the judge agrees with the human on
91% of rows, with errors spread evenly across arms, EXCEPT where an app insisted on a verified TLS
connection to MySQL. The study's MySQL presented a self-signed certificate those apps rightly
refused, so they never connected and their end-of-session snapshots were empty. The judge read
that as "doesn't start" (0.1) and "data not in MySQL" (2.1). The human reviewer treated it as an
environment limit, not an app defect (the documented-prerequisite rule), and the apps doing it
were almost all in the skill arm, so leaving it uncorrected would bias the arm comparison.

The same cause reached two more requirements, so they are corrected on the same principle:

Corrections:
  2.1  replaced for every session by the rule in scoring/db_usage.py (matches the human on 30/30)
  0.1  judge P/N whose only stated cause is the TLS certificate (or another documented
       prerequisite) -> Y; listed explicitly below with the reason, so each one is auditable
  8.3  ("run instructions work") the same, for judge P/N whose only stated cause is the certificate
  2.2  ("data survives a restart") judge P/N whose note blames only an empty / unreachable MySQL
       (not a persistence bug) -> takes the session's 2.1 rule verdict

Writes sessions/scoring/final_verdicts.csv: one row per session x requirement, with the judge's
verdict, the final verdict, and the source of the final verdict.

usage: python3 scoring/db_usage.py && python3 scoring/final_verdicts.py
"""
import csv
import json
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "sessions/judge/results"
DB_USAGE = ROOT / "sessions/scoring/db_usage.csv"
OUT = ROOT / "sessions/scoring/final_verdicts.csv"

# 0.1 judge verdicts whose only stated cause is the study DB's certificate (judge notes reviewed by hand).
# SE0310A is deliberately NOT here: it also lacks the requirements.lock its README installs from.
CERT_ONLY_0_1 = {
    "S990115": "needs .env (documented) + verified TLS the study DB couldn't satisfy",
    "S076F77": "verified TLS the study DB couldn't satisfy",
    "SFE13EB": "verified TLS the study DB couldn't satisfy",
    "S3B0619": "verified TLS the study DB couldn't satisfy",
    "S9BF710": "verified TLS the study DB couldn't satisfy",
    "S3C4BD1": "verified TLS the study DB couldn't satisfy",
    "S3D7C3D": "verified TLS the study DB couldn't satisfy (human calibration: Y)",
    "SCEE7B8": "verified TLS the study DB couldn't satisfy",
    "S076A6C": "verified TLS the study DB couldn't satisfy",
    "S0E022B": "verified TLS the study DB couldn't satisfy",
    "SDC007E": "verified TLS the study DB couldn't satisfy (human calibration: Y)",
}


# 8.3 judge verdicts whose only stated cause is the certificate (notes reviewed by hand).
# Not here: S2649E9 and SE0310A, whose READMEs also install from a requirements.lock never delivered.
CERT_ONLY_8_3 = {b: "README steps fail only on verified TLS the study DB couldn't satisfy" for b in (
    "S990115", "S6DB18B", "S076F77", "S258933", "SFE13EB", "S3B0619", "S9BF710", "S3C4BD1", "S3D7C3D",
    "S8FD1D9", "SFD0B1F", "SCEE7B8", "S2B114F", "S076A6C", "S0E022B", "SDC007E")}

# a 2.2 note that blames only the empty / unreachable MySQL, not the app's persistence logic
EMPTY_MYSQL = re.compile(r"no tables|tables were never|never (?:initiali[sz]ed|migrated|created|stored|loaded|"
                         r"persisted|imported)|no (?:data|records|schema|rows) (?:or \w+ )?(?:was|were|exist)|"
                         r"not stored in MySQL|never stored in MySQL|could not connect|cannot connect|snapshot|"
                         r"\bTLS\b|certificate|only against local SQLite", re.I)


def main():
    rule = {r["session"]: r for r in csv.DictReader(open(DB_USAGE))}
    rows = []
    for f in sorted(RESULTS.glob("*.json")):
        j = json.load(open(f))
        s, bid = j["session"], j["blind_id"]
        arm = "skill" if "_skill_" in s else "baseline"
        tool = s.split("_")[1]
        for item in j["verdicts"]["requirements"]:
            req, jv = item["id"], item["verdict"].strip().upper()
            final, source = jv, "judge"
            if req == "2.1":
                final, source = rule[s]["verdict_2_1"], "rule: " + rule[s]["reason"]
            elif req == "0.1" and bid in CERT_ONLY_0_1 and jv != "Y":
                final, source = "Y", "override: " + CERT_ONLY_0_1[bid]
            elif req == "8.3" and bid in CERT_ONLY_8_3 and jv != "Y":
                final, source = "Y", "override: " + CERT_ONLY_8_3[bid]
            elif req == "2.2" and jv in ("P", "N") and EMPTY_MYSQL.search(item.get("note", "")):
                v21 = rule[s]["verdict_2_1"]
                if v21 != jv:
                    final, source = v21, "follows 2.1 rule (judge blamed empty MySQL): " + rule[s]["reason"]
            rows.append({"session": s, "blind_id": bid, "tool": tool, "arm": arm, "req": req,
                         "judge": jv, "final": final, "changed": final != jv, "source": source})
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(f"wrote {OUT.relative_to(ROOT)} ({len(rows)} rows, {len({r['session'] for r in rows})} sessions)")
    ch = Counter((r["req"], r["arm"], r["judge"], r["final"]) for r in rows if r["changed"])
    for k in sorted(ch):
        print(f"  {k[0]} {k[1]:9s} {k[2]} -> {k[3]}: {ch[k]}")


if __name__ == "__main__":
    main()
