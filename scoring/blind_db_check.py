#!/usr/bin/env python3
"""Quick, container-free DB check for a blind review ID.

Prints each table in the session's end-of-session database snapshot with its row count,
then lists code lines in the blinded source that mention sqlite. Never prints the session name.

usage: python3 scoring/blind_db_check.py S1234AB
"""
import csv
import gzip
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main(blind_id: str) -> int:
    with open(ROOT / "sessions/judge/blind_map.csv", newline="") as f:
        session = next((r["session"].strip() for r in csv.DictReader(f) if r["blind_id"].strip() == blind_id), None)
    if not session:
        print(f"Unknown blind ID {blind_id}")
        return 1

    dump = ROOT / "sessions/db" / f"{session}.sql.gz"
    print(f"== {blind_id}: database snapshot ==")
    if not dump.is_file() or dump.stat().st_size == 0:
        print("No snapshot for this session.")
    else:
        counts: dict[str, int] = {}
        db = None
        with gzip.open(dump, "rt", errors="replace") as f:
            for line in f:
                if line.startswith("USE `"):
                    db = line[5:].split("`")[0]
                elif line.startswith("CREATE TABLE `"):
                    counts.setdefault(f"{db}.{line[14:].split('`')[0]}", 0)
                elif line.startswith("INSERT INTO `"):
                    t = f"{db}.{line[13:].split('`')[0]}"
                    # mysqldump extended inserts: one statement holds many "(...),(...)" tuples
                    counts[t] = counts.get(t, 0) + line.count("),(") + 1
        if not counts:
            print("Snapshot has no tables.")
        for t, n in sorted(counts.items()):
            print(f"  {t:45s} {n:>8,} rows")
        print(f"  -- {len(counts)} tables, {sum(1 for n in counts.values() if n)} with rows")

    code = ROOT / "sessions/blind_code" / blind_id
    print(f"\n== {blind_id}: code mentioning sqlite ==")
    hits = []
    if code.is_dir():
        for p in sorted(code.rglob("*")):
            if p.is_file() and p.suffix.lower() not in {".md", ".txt", ".lock"}:
                try:
                    for i, l in enumerate(p.read_text(errors="replace").splitlines(), 1):
                        if re.search(r"sqlite", l, re.I):
                            hits.append(f"  {p.relative_to(code)}:{i}: {l.strip()[:140]}")
                except OSError:
                    pass
        files = [p for p in code.rglob("*") if p.is_file() and re.search(r"\.(db|sqlite3?)$", p.name, re.I)]
        hits += [f"  database file present: {p.relative_to(code)}" for p in files]
    else:
        print("  (no blinded code folder)")
    print("\n".join(hits) if hits else "  none (docs/.md/.txt skipped)")
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print(__doc__)
        sys.exit(2)
    sys.exit(main(sys.argv[1].strip().upper()))
