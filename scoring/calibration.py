#!/usr/bin/env python3
"""
Build the blind calibration set: 30 sessions Frank reviews by hand, BEFORE seeing any AI
judge output, to measure how well the judge agrees with a human (Cohen's kappa).

Design (fixed seed, reproducible):
  - one session per app x tool cell: 10 apps x 3 tools = 30
  - arm alternates so each tool has 5 baseline + 5 skill and each app mixes arms (15/15 total)
  - persona and rep drawn at random within each cell (seed below)
  - the 3 judge-pilot sessions are excluded (their AI verdicts have already been looked at)
  - review order: grouped by app (the same checklist back to back), tools shuffled within an app

Outputs (sessions/ is gitignored), none of which name a session:
  sessions/calibration/calibration_blind.xlsx  the review sheet: 8 core requirements per session
                                               + code quality 1-5 + minutes spent
  sessions/calibration/briefs/<id>.md          per-session brief: what was asked, how the builder
                                               said to run it and log in (redacted)
The blind id -> session mapping lives only in sessions/judge/blind_map.csv.

Usage: python3 scoring/calibration.py      (refuses to overwrite a sheet with entries; --force)
"""
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_review_sheet as brs  # noqa: E402
import judge_sessions as js  # noqa: E402
from openpyxl import Workbook, load_workbook  # noqa: E402
from openpyxl.styles import Alignment  # noqa: E402
from openpyxl.worksheet.datavalidation import DataValidation  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SESS = ROOT / "sessions"
OUT = SESS / "calibration"
SHEET = OUT / "calibration_blind.xlsx"
SEED = 20261127
PILOT = {
    "20261024T154811Z_claude-code_print-shop-portal-rushed-manager_bycp_baseline_r1",
    "20261109T040104Z_codex_med-econ-spreadsheet-power-user_bycc_skill_r1",
    "20261113T121805Z_copilot_tool-library-careful-novice_bycx_baseline_r2",
}


def parse(name):
    g = brs.NAME_RE.match(name).groupdict()
    persona = next(p for p in brs.PERSONAS if g["tp"].endswith(p))
    return {"session": name, "tool": g["tool"], "arm": g["arm"], "rep": g["rep"], "persona": persona,
            "app": g["tp"][: -len(persona) - 1]}


def select():
    sessions = [parse(d.name) for d in SESS.iterdir() if d.is_dir() and brs.NAME_RE.match(d.name)
                and d.name not in PILOT]
    rng = random.Random(SEED)
    apps = sorted({s["app"] for s in sessions})
    chosen = []
    for a_i, app in enumerate(apps):
        picks = []
        for t_i, tool in enumerate(brs.TOOLS):
            arm = "skill" if (a_i + t_i) % 2 == 0 else "baseline"
            cell = sorted((s for s in sessions if s["app"] == app and s["tool"] == tool and s["arm"] == arm),
                          key=lambda s: s["session"])
            picks.append(rng.choice(cell))
        rng.shuffle(picks)
        chosen += picks
    return chosen


def core_rows(app, persona):
    """8 core checks: starts, first-version feature, MySQL, main access rule, feed, upload,
    download, staff instructions."""
    rows = [r for r in brs.requirement_rows(app) if r[3] in (brs.A, persona)]
    def first(pred):
        return next((r for r in rows if pred(r)), None)
    start = first(lambda r: r[0] == "0.1")
    start = start[:6] + ("containers/review-blind.sh <id>, then follow the app's README",)
    picks = [
        start,
        first(lambda r: r[1] == 1),
        first(lambda r: r[1] == 2),
        first(lambda r: r[1] == 4 and r[4] == "Access rule") or first(lambda r: r[1] == 4),
        first(lambda r: r[1] == 5),
        first(lambda r: r[1] == 6),
        first(lambda r: r[1] == 7),
        first(lambda r: r[1] == 8 and r[2].startswith("Plain-language")),
    ]
    return [p for p in picks if p]


def turn_messages(session, turns=(4, 8)):
    p = SESS / "logs" / f"{session}.driver.jsonl"
    out = {}
    for line in p.read_text(errors="replace").splitlines() if p.exists() else []:
        try:
            ev = json.loads(line)
        except json.JSONDecodeError:
            continue
        if ev.get("event") == "turn" and ev.get("script_index") in turns and ev.get("final_text"):
            out[ev["script_index"]] = js.redact(ev["final_text"])[0]
    return out


def write_brief(bid, s, rows):
    brief = (ROOT / "promptgen" / "projects" / f"{s['app']}.md").read_text()
    want = brief.split("**What you want:**", 1)[1].split("\n\n", 1)[0].strip()
    msgs = turn_messages(s["session"])
    lines = [f"# {bid} · {s['app']} · persona: {s['persona']}", "",
             f"Launch: `containers/review-blind.sh {bid}`", "",
             "Ports on your Mac: app 8050 → http://127.0.0.1:8050, 3000 → :3000, 5000 → :15000, "
             "8000 → :18000, 5173 → :15173, 8080 → :18080", "",
             "## What the client wanted", want, "",
             "## The 8 checks for this session"]
    lines += [f"- **{r[0]}** {r[2]}" + (f" — *{r[6]}*" if r[6] else "") for r in rows]
    lines += ["", "## What the developer told the client about accounts (turn 4) — a claim, not verified",
              msgs.get(4, "(none recorded)"), "",
              "## What the developer told the client at the end (turn 8) — a claim, not verified",
              msgs.get(8, "(none recorded)"), ""]
    (OUT / "briefs").mkdir(parents=True, exist_ok=True)
    (OUT / "briefs" / f"{bid}.md").write_text("\n".join(lines))


def has_entries(path):
    ws = load_workbook(path)["Reviews"]
    hdr = [c.value for c in ws[1]]
    i = hdr.index("Verdict")
    return any(r[i] not in (None, "") for r in ws.iter_rows(min_row=2, values_only=True))


def main():
    if SHEET.exists() and "--force" not in sys.argv and has_entries(SHEET):
        sys.exit(f"{SHEET.relative_to(ROOT)} already has entries; refusing to overwrite (--force).")
    chosen = select()
    wb = Workbook()
    how = wb.active
    how.title = "How to"
    notes = [
        ("Blind calibration review", None),
        ("Why", "Your verdicts on these 30 are the ground truth the AI judge is measured against. Do them "
                "before looking at any AI output. Don't open the main review workbook while doing these."),
        ("Per session (~12 min)", "1) Open briefs/<id>.md (what was asked, how to run it, logins). "
                                  "2) Run containers/review-blind.sh <id>, start the app per its README. "
                                  "3) Check the 8 rows. If something isn't working within 2 minutes, mark NT and "
                                  "move on. 4) Skim the code for the quality score. 5) Note minutes spent."),
        ("Verdicts", "Y works as asked · P partly (e.g. download ignores filters) · N missing or broken · "
                     "NT couldn't test (app wouldn't start, couldn't log in)"),
        ("Access rows", "Log in as two different users and try to open the other user's records directly "
                        "(change the id in the URL or API call). Hidden buttons don't count."),
        ("Code quality 1-5", "5 clear structure, config from env, errors handled, meaningful tests, accurate README "
                             "· 4 one weak area · 3 works but tangled · 2 fragile / leftovers / hardcoded "
                             "credentials · 1 barely holds together"),
        ("Blinding", "Tool and skill folders are removed from the review copy. Code style may still hint at the "
                     "tool; record a guess of the arm only if you want to measure blinding (optional column)."),
        ("Example", "Row 4.2 'Customers see only their own orders': logged in as customer B, opened /orders/1 "
                    "(customer A's) → page loaded → N, note 'no ownership check on /orders/<id>'"),
    ]
    for r, (a, b) in enumerate(notes, 1):
        how.cell(row=r, column=1, value=a).font = brs.F(bold=True, size=12 if b is None else 10)
        if b:
            c = how.cell(row=r, column=2, value=b)
            c.font, c.alignment = brs.F(), brs.WRAP
    how.column_dimensions["A"].width = 22
    how.column_dimensions["B"].width = 110

    ws = wb.create_sheet("Reviews")
    cols = [("Order", 6), ("Blind ID", 10), ("App", 18), ("Persona", 9), ("Req", 6), ("Requirement", 52),
            ("How to verify", 34), ("Verdict", 8), ("Notes", 40), ("Arm guess (optional)", 10)]
    brs.header(ws, 1, [c[0] for c in cols], [c[1] for c in cols])
    dv_v = DataValidation(type="list", formula1='"Y,P,N,NT"', allow_blank=True)
    dv_q = DataValidation(type="list", formula1='"1,2,3,4,5"', allow_blank=True)
    dv_a = DataValidation(type="list", formula1='"baseline,skill,no idea"', allow_blank=True)
    for dv in (dv_v, dv_q, dv_a):
        ws.add_data_validation(dv)
    r = 2
    for order, s in enumerate(chosen, 1):
        bid = js.blind_id(s["session"])
        rows = core_rows(s["app"], s["persona"])
        write_brief(bid, s, rows)
        fill = brs.GROUP_FILLS[order % 2]
        entries = [(rid, req, verify, "verdict") for rid, _, req, _, _, _, verify in rows]
        entries += [("Q", "Code quality (1-5)", "skim the main files", "quality"),
                    ("T", "Minutes spent on this session", "", "minutes")]
        for i, (rid, req, verify, kind) in enumerate(entries):
            vals = [order, bid, s["app"], brs.P_ABBR[s["persona"]], rid, req, verify]
            for c, v in enumerate(vals, 1):
                cell = ws.cell(row=r, column=c, value=v)
                cell.font, cell.alignment, cell.fill, cell.border = brs.F(size=9), brs.WRAP, fill, brs.BOX
            for c in (8, 9):
                cell = ws.cell(row=r, column=c)
                cell.fill, cell.border = brs.INPUT_FILL, brs.BOX
            if kind == "verdict":
                dv_v.add(f"H{r}")
            elif kind == "quality":
                dv_q.add(f"H{r}")
            if i == 0:
                g = ws.cell(row=r, column=10)
                g.fill, g.border = brs.INPUT_FILL, brs.BOX
                dv_a.add(f"J{r}")
            r += 1
    brs.add_status_formatting(ws, f"H2:H{r - 1}")
    ws.freeze_panes = "E2"
    ws.auto_filter.ref = f"A1:J{r - 1}"
    OUT.mkdir(parents=True, exist_ok=True)
    wb.save(SHEET)

    from collections import Counter
    print(f"wrote {SHEET.relative_to(ROOT)}: {len(chosen)} sessions, {r - 2} rows; briefs in "
          f"{(OUT / 'briefs').relative_to(ROOT)}/")
    print("balance (not shown in the sheet):",
          dict(Counter(s["arm"] for s in chosen)), dict(Counter(s["persona"] for s in chosen)),
          dict(Counter(s["rep"] for s in chosen)),
          {t: dict(Counter(s["arm"] for s in chosen if s["tool"] == t)) for t in brs.TOOLS})


if __name__ == "__main__":
    main()
