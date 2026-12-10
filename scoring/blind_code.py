#!/usr/bin/env python3
"""
Blinded read-only copies of every session's source, for searching code during blind reviews
(adjudication, precision sample, calibration) without starting a container.

  sessions/blind_code/<blind id>/...   the session's delivered source files

Same selection and redaction as the AI judge's bundles (scoring/judge_sessions.py): tool and
skill folders, agent instruction files, .env files, seed data, vendored/minified files and
`staticfiles/` are left out; tool and vendor names are redacted and lines that cite the skill
are blanked (line numbers are kept, so file:line references still match). Nothing here names a
session; the mapping stays in sessions/judge/blind_map.csv.

Open a folder in VS Code (File > Open Folder > sessions/blind_code/S3D7C3D) and search it.
These are copies: the originals in sessions/ are never touched.

Usage: python3 scoring/blind_code.py            # all sessions (rebuilds the folder)
"""
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_review_sheet as brs  # noqa: E402
import judge_sessions as js  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "sessions" / "blind_code"


def main():
    if OUT.exists():
        shutil.rmtree(OUT)
    names = sorted(d.name for d in (ROOT / "sessions").iterdir() if d.is_dir() and brs.NAME_RE.match(d.name))
    for name in names:
        bid = js.blind_id(name)
        for rel, text in js.code_files(name):
            dest = OUT / bid / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            if text is None or text == "MINIFIED":
                dest.with_name(dest.name + ".OMITTED.txt").write_text("omitted: too large or minified\n")
                continue
            dest.write_text(js.redact(text)[0])
    print(f"wrote {OUT.relative_to(ROOT)}/ for {len(names)} sessions")


if __name__ == "__main__":
    main()
