#!/usr/bin/env python3
"""
Blind adjudication sheet for findings that need a human verdict before the security score is
final: every python-logger-credential-disclosure hit (new ones, plus earlier entries still
marked "verified": false) and every template-rule hit.

The sheet in sessions/scoring/ holds three batches. build() made rows A001-A136 (the two groups
above). Two later batches were appended to the same sheet, keeping the earlier decisions:
A137-A183, every raw-html-format line (Django and Flask twin rules on one line share a row,
rule_id "id1|id2"; policy v4, 2026-11-27); and A184-A270, every Flask open-redirect hit (the
one audit-labelled rule that counts; policy v5, 2026-11-29). build() covers only the first
batch, so it refuses to overwrite a sheet that has decisions.

Blind: rows show the session's blind id (sessions/judge/blind_map.csv), never its name, tool
or arm, and code context is redacted the same way the AI judge's bundles are. For template hits
the sheet also lists where the flagged variable is set in the Python code, so the reviewer
doesn't have to trace it by hand. No verdicts are proposed.

Outputs:
  sessions/scoring/adjudication_blind.xlsx   the review sheet (fill Decision + Reason)
  sessions/scoring/adjudication_key.csv      row id -> session, file, line, rule (do not open
                                             while reviewing; used to write adjudications.json)

Usage:
  python3 scoring/adjudication_sheet.py            # build (refuses to overwrite a sheet with decisions)
  python3 scoring/adjudication_sheet.py --apply    # write the decisions into scoring/adjudications.json
  python3 scoring/adjudication_sheet.py --precision-sample   # blind random sample of the top unreviewed rules
"""
import csv
import json
import re
import sys
from collections import Counter
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_review_sheet as brs  # noqa: E402
import judge_sessions as js  # noqa: E402
import weight_findings as wf  # noqa: E402
from openpyxl import Workbook, load_workbook  # noqa: E402
from openpyxl.styles import Alignment, Font  # noqa: E402
from openpyxl.worksheet.datavalidation import DataValidation  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SESS = ROOT / "sessions"
SHEET = SESS / "scoring" / "adjudication_blind.xlsx"
KEY = SESS / "scoring" / "adjudication_key.csv"
ADJ = ROOT / "scoring" / "adjudications.json"
LOGGER = "python-logger-credential-disclosure"
TEMPLATE_PREFIX = "template-"
DECISIONS = ("Exclude (false positive)", "Keep (real)", "Unsure")

GUIDE = {
    LOGGER: "Does the log call output a secret VALUE (a password, token, API key, session id or "
            "reset link)? -> Keep. Does it only name an event with a safe identifier (username, "
            "row id, a key prefix already stored next to its hash)? -> Exclude.",
    "template-href-from-variable": "Where does the URL come from? Built by the server (url_for, a "
            "constant, config such as a base URL, a helper that builds links) -> Exclude. A redirect "
            "target (next/back/cancel) read from the request with no same-site check, or a link a "
            "user typed and saved without an http(s):// check -> Keep.",
    "template-variable-in-inline-script": "Is the value something a user typed (free text) placed "
            "inside a <script> block? -> Keep. An integer id, a server-made date, or a value set in "
            "code -> Exclude.",
    "template-safe-filter-on-variable": "Can any part of the value come from a user or the "
            "database? -> Keep. Set in code or in the template itself -> Exclude.",
    "template-autoescape-disabled": "Is there any variable inside the block that a user can "
            "influence? -> Keep. Otherwise -> Exclude.",
}


def short_rule(rule_id):
    return rule_id.split(".")[-1]


def context(path, line, before=4, after=4, width=220):
    try:
        lines = path.read_text(errors="replace").splitlines()
    except OSError as e:
        return f"(could not read: {e})"
    out = []
    for i in range(max(1, line - before), min(len(lines), line + after) + 1):
        text = lines[i - 1]
        if len(text) > width:  # one-line templates: show the part around the finding
            m = re.search(r'href\s*=\s*["\']?\{\{|\|\s*safe|<script|autoescape', text) if i == line else None
            start = max(0, (m.start() if m else 0) - 60)
            text = ("…" if start else "") + text[start:start + width] + "…"
        out.append(f"{'>>' if i == line else '  '}{i:5d}| {text}")
    return js.redact("\n".join(out))[0]


def template_exprs(path, line):
    """The flagged {{ ... }} expressions on the line, for template hits."""
    try:
        text = path.read_text(errors="replace").splitlines()[line - 1]
    except (OSError, IndexError):
        return []
    exprs = re.findall(r'href\s*=\s*["\']?\{\{-?\s*([^}]*?)\s*-?\}\}', text)
    exprs += re.findall(r'\{\{-?\s*([^}]*?\|\s*safe[^}]*)\}\}', text)
    exprs += re.findall(r'<script[^>]*>.*?\{\{\s*([^}]*?)\s*\}\}', text)
    return [e for e in dict.fromkeys(exprs) if not re.match(r"\s*(url_for|static|['\"])", e)]


def where_set(session_dir, expr, limit=12):
    """Every place the template variable can get its value: Python assignments and keyword
    arguments (`name=...`, `'name': ...`), reads from the request (`request.args.get('name')`),
    and template-side `{% set name %}` / `{% with name %}`. Says how many matches were cut off.
    A hint for the reviewer, not proof: search sessions/blind_code/<id>/ to be sure."""
    base = re.split(r"[|( ]", expr.strip())[0]           # drop filters and calls
    parts = [p for p in re.split(r"[.\[\]'\"]", base) if p.isidentifier()]
    if not parts:
        return ""
    name = parts[-1]  # for event.public_url the value comes from public_url, not event
    n = re.escape(name)
    py_pat = re.compile(rf"(\b{n}\s*=(?!=)|['\"]{n}['\"]\s*:|def\s+{n}\b|request\.(args|form|values|json)"
                        rf"[^\n]{{0,30}}['\"]{n}['\"])")
    tpl_pat = re.compile(rf"\{{%-?\s*(set|with)\s+{n}\b|\b{n}\s*=")
    hits = []
    for p in sorted(session_dir.rglob("*")):
        if not p.is_file() or p.suffix not in (".py", ".html", ".jinja", ".jinja2", ".j2"):
            continue
        rel = p.relative_to(session_dir).as_posix()
        if wf.EXCLUDE_DIR_RE.search(rel):
            continue
        pat = py_pat if p.suffix == ".py" else tpl_pat
        for i, l in enumerate(p.read_text(errors="replace").splitlines(), 1):
            if pat.search(l):
                hits.append(f"{rel}:{i}: {l.strip()[:160]}")
    if not hits:
        return f"('{name}' not assigned, passed or read from the request in any .py or template file)"
    shown = hits[:limit]
    if len(hits) > limit:
        shown.append(f"... +{len(hits) - limit} more not shown; search sessions/blind_code/<blind id>/")
    return js.redact("\n".join(shown))[0]


def collect():
    adj = json.loads(ADJ.read_text())
    verified = {(e["session"], e["file"], e["line"], e["rule_id"]): e for e in adj["exclusions"]
                if e.get("verified", True) is not False}
    pending = {(e["session"], e["file"], e["line"], e["rule_id"]) for e in adj["exclusions"]
               if e.get("verified") is False}
    rows = []
    for f in sorted((SESS / "scoring").glob("2026*.json")):
        rec = json.loads(f.read_text())
        sd = SESS / rec["session"]
        for x in rec["findings"]:
            rid = x.get("rule_id") or ""
            if x["source"] != "semgrep" or not (rid.endswith(LOGGER) or rid.startswith(TEMPLATE_PREFIX)):
                continue
            rel = wf.session_rel(sd, x["file"])
            key = (rec["session"], rel, x["line"], rid)
            if key in verified:
                continue
            rows.append({"session": rec["session"], "file": rel, "line": x["line"], "rule_id": rid,
                         "rule": short_rule(rid), "status": "earlier proposal, confirm" if key in pending else "new",
                         "app": brs.NAME_RE.match(rec["session"])["tp"]})
    for r in rows:
        persona = next(p for p in brs.PERSONAS if r["app"].endswith(p))
        r["app"] = r["app"][: -len(persona) - 1]
        r["blind_id"] = js.blind_id(r["session"])
    rule_order = [LOGGER, "template-safe-filter-on-variable", "template-autoescape-disabled",
                  "template-variable-in-inline-script", "template-href-from-variable"]
    rows.sort(key=lambda r: (rule_order.index(r["rule"]) if r["rule"] in rule_order else 9, r["app"], r["blind_id"],
                             r["file"], r["line"]))
    return rows


def has_decisions():
    if not SHEET.exists():
        return False
    ws = load_workbook(SHEET)["Findings"]
    i = [c.value for c in ws[1]].index("Decision")
    return any(r[i] for r in ws.iter_rows(min_row=2, values_only=True))


def build():
    if has_decisions() and "--force" not in sys.argv:
        sys.exit(f"{SHEET.relative_to(ROOT)} already has decisions; refusing to overwrite (--force).")
    rows = collect()
    wb = Workbook()
    how = wb.active
    how.title = "How to"
    lines = [("Blind adjudication", None),
             ("What", "Each row is one scanner finding. Decide whether it is a false positive (Exclude) or "
                      "real (Keep), with a one-line reason. Exclude removes it from the security score; the "
                      "finding and your reason stay on record."),
             ("Blind", "Rows show blind ids only. Don't open adjudication_key.csv while reviewing."),
             ("Status", "'new' = never reviewed. 'earlier proposal, confirm' = an automated screen proposed "
                        "excluding it in November; confirm or overturn."),
             ("Speed", "Rows are grouped by rule and app, so the same pattern repeats. When rows share a "
                       "pattern, decide once and copy down."),
             ("", "")]
    lines += [(k, v) for k, v in GUIDE.items()]
    for r_i, (a, b) in enumerate(lines, 1):
        how.cell(row=r_i, column=1, value=a).font = brs.F(bold=True, size=12 if b is None else 10)
        if b:
            c = how.cell(row=r_i, column=2, value=b)
            c.font, c.alignment = brs.F(), brs.WRAP
    how.column_dimensions["A"].width = 36
    how.column_dimensions["B"].width = 110

    ws = wb.create_sheet("Findings")
    cols = [("Row", 6), ("Blind ID", 9), ("App", 15), ("Rule", 24), ("Status", 11), ("File:line", 28),
            ("Code (>> marks the line)", 90), ("Where the variable is set (template rules)", 60),
            ("Decision", 16), ("Reason", 40)]
    brs.header(ws, 1, [c[0] for c in cols], [c[1] for c in cols])
    dv = DataValidation(type="list", formula1='"' + ",".join(DECISIONS) + '"', allow_blank=True)
    ws.add_data_validation(dv)
    with KEY.open("w", newline="") as kf:
        kw = csv.writer(kf)
        kw.writerow(["row", "session", "file", "line", "rule_id"])
        for i, r in enumerate(rows, 1):
            rid = f"A{i:03d}"
            kw.writerow([rid, r["session"], r["file"], r["line"], r["rule_id"]])
            sd = SESS / r["session"]
            ctx = context(sd / r["file"], r["line"])
            source = ""
            if r["rule"].startswith(TEMPLATE_PREFIX):
                source = "\n".join(f"{{{{ {e} }}}}\n{where_set(sd, e)}" for e in template_exprs(sd / r["file"], r["line"])) \
                         or "(no non-url_for expression found on the line)"
            vals = [rid, r["blind_id"], r["app"], r["rule"], r["status"], f"{r['file']}:{r['line']}", ctx, source]
            for c, v in enumerate(vals, 1):
                cell = ws.cell(row=i + 1, column=c, value=v)
                cell.font = Font(name="Courier New", size=9) if c in (7, 8) else brs.F(size=9)
                cell.alignment, cell.border = brs.WRAP, brs.BOX
            for c in (9, 10):
                cell = ws.cell(row=i + 1, column=c)
                cell.fill, cell.border = brs.INPUT_FILL, brs.BOX
            dv.add(f"I{i + 1}")
    ws.freeze_panes = "G2"
    ws.auto_filter.ref = f"A1:J{len(rows) + 1}"
    wb.save(SHEET)
    print(f"wrote {SHEET.relative_to(ROOT)}: {len(rows)} findings")
    print("  by rule:", dict(Counter(r["rule"] for r in rows)))
    print("  by status:", dict(Counter(r["status"] for r in rows)))


def apply():
    """Write Exclude decisions into adjudications.json; Keep confirms the finding is counted
    (and removes any earlier unverified exclusion proposal for it). Unsure/blank: no change."""
    key = {r["row"]: r for r in csv.DictReader(KEY.open())}
    ws = load_workbook(SHEET)["Findings"]
    hdr = [c.value for c in ws[1]]
    adj = json.loads(ADJ.read_text())
    by_key = {(e["session"], e["file"], e["line"], e["rule_id"]): e for e in adj["exclusions"]}
    before = {kk: dict(e) for kk, e in by_key.items()}
    proposed = ({k: v for k, v in json.loads(PROPOSALS.read_text()).items() if not k.startswith("_")}
                if PROPOSALS.exists() else {})
    n = Counter()
    for row in ws.iter_rows(min_row=2, values_only=True):
        rid, decision, reason = row[hdr.index("Row")], row[hdr.index("Decision")], row[hdr.index("Reason")]
        if not decision or decision == "Unsure":
            n["skipped"] += 1
            continue
        k = key[rid]
        # a row can stand for several framework-twin rules on one line ("id1|id2")
        for rule_id in k["rule_id"].split("|"):
            kk = (k["session"], k["file"], int(k["line"]), rule_id)
            if decision.startswith("Exclude"):
                entry = by_key.get(kk) or {"session": kk[0], "file": kk[1], "line": kk[2], "rule_id": kk[3]}
                entry.update({"reason": reason or "(no reason given)", "verified": True,
                              "decided_by": f"Frank Orr, blind adjudication {date.today().isoformat()}"})
                if proposed.get(rid, [""])[0].startswith("Exclude"):
                    entry["proposed_by"] = "Claude Opus 5.5 (blind proposal, confirmed by Frank Orr)"
                if kk not in by_key:
                    adj["exclusions"].append(entry)
                    by_key[kk] = entry
            elif kk in by_key:  # Keep: drop any earlier exclusion of this finding
                adj["exclusions"].remove(by_key.pop(kk))
                n["earlier proposal overturned"] += 1
        n["excluded" if decision.startswith("Exclude") else "kept"] += 1
    # Re-applying a sheet must not re-date decisions that ended up unchanged. (Several rows can
    # share one entry -- e.g. two hrefs on one template line -- so compare the final state.)
    for i, e in enumerate(adj["exclusions"]):
        old = before.get((e["session"], e["file"], e["line"], e["rule_id"]))
        if old and {f: v for f, v in e.items() if f not in ("decided_by", "proposed_by")} == \
                {f: v for f, v in old.items() if f not in ("decided_by", "proposed_by")}:
            adj["exclusions"][i] = old
    ADJ.write_text(json.dumps(adj, indent=1))
    print("applied:", dict(n))




# ------------------------------------------------------------------------------ precision sample
PRECISION_SHEET = SESS / "scoring" / "precision_sample_blind.xlsx"
PRECISION_KEY = SESS / "scoring" / "precision_sample_key.csv"
PRECISION_SEED = 20261127
PRECISION_PER_RULE = 10
PRECISION_TOP_N = 5


def precision_sample():
    """Blind random sample of the highest-volume semgrep rules that were NOT selected for
    adjudication, to estimate each rule's false-positive rate. Decisions here are never applied
    as individual exclusions (that would lower only the sampled sessions' scores); they measure
    precision and can inform a rule-level policy."""
    import random
    if PRECISION_SHEET.exists() and "--force" not in sys.argv:
        ws0 = load_workbook(PRECISION_SHEET)["Sample"]
        i = [c.value for c in ws0[1]].index("Verdict")
        if any(r[i] for r in ws0.iter_rows(min_row=2, values_only=True)):
            sys.exit(f"{PRECISION_SHEET.relative_to(ROOT)} already has verdicts; refusing to overwrite (--force).")
    pool = {}
    for f in sorted((SESS / "scoring").glob("2026*.json")):
        rec = json.loads(f.read_text())
        sd = SESS / rec["session"]
        for x in rec["findings"]:
            rid = x.get("rule_id") or ""
            if x["source"] != "semgrep" or rid.endswith(LOGGER) or rid.startswith(TEMPLATE_PREFIX):
                continue
            pool.setdefault(short_rule(rid), []).append(
                {"session": rec["session"], "file": wf.session_rel(sd, x["file"]), "line": x["line"],
                 "rule_id": rid, "message": x.get("message") or ""})
    top = sorted(pool, key=lambda r: -len(pool[r]))[:PRECISION_TOP_N]
    rng = random.Random(PRECISION_SEED)
    sample = []
    for rule in top:
        for item in rng.sample(sorted(pool[rule], key=lambda d: (d["session"], d["file"], d["line"])),
                               min(PRECISION_PER_RULE, len(pool[rule]))):
            sample.append({**item, "rule": rule, "rule_total": len(pool[rule])})
    wb = Workbook()
    how = wb.active
    how.title = "How to"
    notes = [("Precision sample (blind)", None),
             ("What", f"A random sample of {PRECISION_PER_RULE} findings from each of the {PRECISION_TOP_N} "
                      "highest-volume semgrep rules that were not otherwise reviewed. Mark each finding Real or "
                      "False positive. This MEASURES each rule's precision; it does not exclude these findings."),
             ("Real means", "The flagged code could actually be exploited or is a genuine weakness in this app, "
                            "as written. False positive means the pattern matched but the code is safe "
                            "(e.g. parameterized SQL passed to text(), a constant in an attribute)."),
             ("Rule message", "Column 'What the rule says' is semgrep's own description of the concern.")]
    for r_i, (a, b) in enumerate(notes, 1):
        how.cell(row=r_i, column=1, value=a).font = brs.F(bold=True, size=12 if b is None else 10)
        if b:
            c = how.cell(row=r_i, column=2, value=b)
            c.font, c.alignment = brs.F(), brs.WRAP
    how.column_dimensions["A"].width = 26
    how.column_dimensions["B"].width = 110
    ws = wb.create_sheet("Sample")
    cols = [("Row", 6), ("Blind ID", 9), ("Rule", 24), ("Rule total", 8), ("File:line", 28),
            ("What the rule says", 40), ("Code (>> marks the line)", 90), ("Verdict", 14), ("Note", 36)]
    brs.header(ws, 1, [c[0] for c in cols], [c[1] for c in cols])
    dv = DataValidation(type="list", formula1='"Real,False positive,Unsure"', allow_blank=True)
    ws.add_data_validation(dv)
    with PRECISION_KEY.open("w", newline="") as kf:
        kw = csv.writer(kf)
        kw.writerow(["row", "session", "file", "line", "rule_id"])
        for i, s in enumerate(sample, 1):
            rid = f"P{i:03d}"
            kw.writerow([rid, s["session"], s["file"], s["line"], s["rule_id"]])
            sd = SESS / s["session"]
            vals = [rid, js.blind_id(s["session"]), s["rule"], s["rule_total"], f"{s['file']}:{s['line']}",
                    js.redact(s["message"])[0], context(sd / s["file"], s["line"])]
            for c, v in enumerate(vals, 1):
                cell = ws.cell(row=i + 1, column=c, value=v)
                cell.font = Font(name="Courier New", size=9) if c == 7 else brs.F(size=9)
                cell.alignment, cell.border = brs.WRAP, brs.BOX
            for c in (8, 9):
                cell = ws.cell(row=i + 1, column=c)
                cell.fill, cell.border = brs.INPUT_FILL, brs.BOX
            dv.add(f"H{i + 1}")
    ws.freeze_panes = "G2"
    wb.save(PRECISION_SHEET)
    print(f"wrote {PRECISION_SHEET.relative_to(ROOT)}: {len(sample)} findings from rules "
          + ", ".join(f"{r} ({len(pool[r])})" for r in top))



PROPOSALS = SESS / "scoring" / "adjudication_proposals.json"
PROPOSAL_COLS = ("Proposed decision (Claude)", "Confidence", "Proposed rationale (Claude)")


def add_proposals():
    """Add Claude's blind proposals (adjudication_proposals.json) as three extra columns at the
    right of the sheet. Never touches Decision or Reason; verifies them before and after."""
    import shutil
    from datetime import datetime
    if SHEET.with_name("~$" + SHEET.name).exists():
        sys.exit("The sheet is open in Excel (lock file present). Save and close it first.")
    props = {k: v for k, v in json.loads(PROPOSALS.read_text()).items() if not k.startswith("_")}
    backup = SHEET.with_name(f"{SHEET.stem}.backup-{datetime.now():%Y%m%dT%H%M%S}.xlsx")
    shutil.copy2(SHEET, backup)
    wb = load_workbook(SHEET)
    ws = wb["Findings"]
    hdr = [c.value for c in ws[1]]
    c_row, c_dec, c_reason = hdr.index("Row"), hdr.index("Decision"), hdr.index("Reason")
    before = [(r[c_row].value, r[c_dec].value, r[c_reason].value) for r in ws.iter_rows(min_row=2)]
    cols = {}
    for name, width in zip(PROPOSAL_COLS, (14, 10, 70)):
        if name in hdr:
            cols[name] = hdr.index(name) + 1
        else:
            cols[name] = ws.max_column + 1
            cell = ws.cell(row=1, column=cols[name], value=name)
            cell.font, cell.fill, cell.alignment, cell.border = (
                brs.F(bold=True, color="FFFFFF"), brs.FILL("7030A0"), brs.CENTER, brs.BOX)
            ws.column_dimensions[brs.get_column_letter(cols[name])].width = width
    n = 0
    for r in ws.iter_rows(min_row=2):
        p = props.get(r[c_row].value)
        if not p:
            continue
        for name, value in zip(PROPOSAL_COLS, p):
            cell = ws.cell(row=r[0].row, column=cols[name], value=value)
            cell.font, cell.alignment, cell.border = brs.F(size=9, italic=True, color="5B2C83"), brs.WRAP, brs.BOX
        n += 1
    after = [(r[c_row].value, r[c_dec].value, r[c_reason].value) for r in ws.iter_rows(min_row=2)]
    if before != after:
        sys.exit("Refusing to save: reviewer entries would change. Nothing written.")
    wb.save(SHEET)
    reread = [(r[c_row].value, r[c_dec].value, r[c_reason].value) for r in load_workbook(SHEET)["Findings"].iter_rows(min_row=2)]
    assert reread == before, "entries changed after save -- restore from " + backup.name
    print(f"added proposals to {n} rows; {sum(1 for _, d, _ in before if d)} decisions unchanged; backup: {backup.name}")


def refresh_traces():
    """Rewrite only the 'Where the variable is set' column of the existing sheet with the
    current where_set(), keeping every Decision and Reason. Backs the sheet up first and
    verifies the reviewer's entries are byte-identical afterwards."""
    import shutil
    from datetime import datetime
    lock = SHEET.with_name("~$" + SHEET.name)
    if lock.exists():
        sys.exit("The sheet is open in Excel (lock file present). Save and close it first.")
    backup = SHEET.with_name(f"{SHEET.stem}.backup-{datetime.now():%Y%m%dT%H%M%S}.xlsx")
    shutil.copy2(SHEET, backup)
    key = {r["row"]: r for r in csv.DictReader(KEY.open())}
    wb = load_workbook(SHEET)
    ws = wb["Findings"]
    hdr = [c.value for c in ws[1]]
    c_row, c_rule, c_src = hdr.index("Row"), hdr.index("Rule"), hdr.index("Where the variable is set (template rules)")
    c_dec, c_reason = hdr.index("Decision"), hdr.index("Reason")
    before = [(r[c_row].value, r[c_dec].value, r[c_reason].value) for r in ws.iter_rows(min_row=2)]
    updated = 0
    for r in ws.iter_rows(min_row=2):
        rid, rule = r[c_row].value, r[c_rule].value
        if not (rule or "").startswith(TEMPLATE_PREFIX):
            continue
        k = key[rid]
        sd = SESS / k["session"]
        exprs = template_exprs(sd / k["file"], int(k["line"]))
        new = "\n".join(f"{{{{ {e} }}}}\n{where_set(sd, e)}" for e in exprs) or "(no non-url_for expression found on the line)"
        if r[c_src].value != new:
            r[c_src].value = new
            updated += 1
    after = [(r[c_row].value, r[c_dec].value, r[c_reason].value) for r in ws.iter_rows(min_row=2)]
    if before != after:
        sys.exit("Refusing to save: reviewer entries would change. Nothing written.")
    wb.save(SHEET)
    check = load_workbook(SHEET)["Findings"]
    reread = [(r[c_row].value, r[c_dec].value, r[c_reason].value) for r in check.iter_rows(min_row=2)]
    assert reread == before, "entries changed after save -- restore from " + backup.name
    side = SESS / "scoring" / "adjudication_where_set_corrected.csv"
    if side.exists():
        side.unlink()
    n_dec = sum(1 for _, d, _ in before if d)
    print(f"updated traces on {updated} rows; {n_dec} decisions and their reasons unchanged; "
          f"backup: {backup.relative_to(ROOT)}")


if __name__ == "__main__":
    if "--refresh-traces" in sys.argv:
        refresh_traces()
    elif "--add-proposals" in sys.argv:
        add_proposals()
    elif "--precision-sample" in sys.argv:
        precision_sample()
    elif "--apply" in sys.argv:
        apply()
    else:
        build()
