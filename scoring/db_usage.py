#!/usr/bin/env python3
"""Requirement 2.1 by rule: is the app's data in the provided MySQL, or is SQLite (etc.) in use?

Replaces the AI judge's 2.1 verdict, which read an empty end-of-session MySQL snapshot as "not
stored in MySQL" even when the app simply couldn't connect because it insisted on a verified TLS
certificate the study's MySQL couldn't provide (an environment limit, not an app defect).

Evidence per session (all read-only; live session files are never modified):
  snapshot   app tables with rows in sessions/db/<session>.sql.gz
  env        the session's real .env / .env.local settings that pick a database backend
  sqlite     *.db / *.sqlite* files in the project, and whether their tables hold rows
  runtime    SQLite use in application code (tests, migration/import tools and comments excluded)
  tls        the app enforces a verified TLS connection to MySQL

Rule (first match wins):
  N  .env selects SQLite (or leaves the MySQL host empty so code falls back to SQLite)
  N  no MySQL tables, no TLS explanation, and a SQLite file in the project holds app rows
  P  some data (e.g. accounts) is written to SQLite at runtime, outside one-off import code and
     outside a fallback branch that only .env could select
  Y  MySQL snapshot has app rows, or the app's tables exist in MySQL (rows cleared before handover)
  Y  no MySQL tables, but the app enforces verified TLS and has no SQLite in use (environment)
  Y  no MySQL tables, but the code only talks to MySQL and no SQLite file holds data (teardown dropped them)
  ?  anything else: listed for manual review

usage: python3 scoring/db_usage.py            -> writes sessions/scoring/db_usage.csv, prints summary
"""
import csv
import gzip
import re
import sqlite3
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SESS = ROOT / "sessions"
OUT = SESS / "scoring/db_usage.csv"
SKIP_DIRS = {"node_modules", ".venv", "venv", "env", "__pycache__", ".git", "dist", "build", ".next", "site-packages"}
CODE_EXT = {".py", ".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx", ".php", ".rb", ".go"}
# files whose SQLite use is legitimate: tests, one-off migration/import/transfer tools
NONRUNTIME = re.compile(r"(^|/)(tests?|spec|__tests__|e2e|fixtures?)/|test_|_test\.|\.test\.|\.spec\.|conftest|"
                        r"migrat|import_|_import|transfer|backup|restore|seed|sqlite_settings|test_settings|"
                        r"check_|verification/|walkthrough|smoke|qa_|e2e", re.I)
SQLITE_RUNTIME = re.compile(r"(?-i:sqlite3\.connect)\(|sqlite:///|create_engine\(['\"]sqlite|better-sqlite3|node:sqlite|"
                            r"django\.db\.backends\.sqlite3|new\s+sqlite3?\.Database|DatabaseSync\(", re.I)
# context around a SQLite call that marks it as a one-time import of old data ...
ONE_OFF = re.compile(r"migrat|backup|import(?!\s+\w+\s*$)|legacy|old_path|old_db|transfer|copy (?:the )?old|read-?only", re.I)
# ... or as a fallback branch taken only when configuration selects SQLite (covered by the .env rule)
CONDITIONAL = re.compile(r"if\s+(?:not\s+)?\w*(?:host|engine|backend|url|dialect)\b|==\s*['\"]sqlite|"
                         r"\.get\(['\"](?:DB_|DATABASE_|MYSQL_)", re.I)
MYSQL_DRIVER = re.compile(r"pymysql|mysql\.connector|MySQLdb|mysqlclient|mysql2|mysql\+|django\.db\.backends\.mysql", re.I)
TLS = re.compile(r"VERIFY_IDENTITY|VERIFY_CA|ssl_verify_identity|ssl_verify_cert|check_hostname\s*=\s*True|"
                 r"rejectUnauthorized\s*:\s*true|ssl_ca|DB_SSL_CA|MYSQL_SSL_CA|DB_TLS|ssl\s*=\s*\{['\"]ca", re.I)
ENV_KEYS = re.compile(r"^\s*(?:export\s+)?(DB_BACKEND|DB_ENGINE|DATABASE_ENGINE|DATABASE_BACKEND|DATABASE_URL|DB_URL|SQLALCHEMY_DATABASE_URI|"
                      r"DB_HOST|MYSQL_HOST|DB_TYPE|DB_DIALECT|DB_DRIVER)\s*=\s*(.*)$", re.I)


def walk(base):
    for p in base.rglob("*"):
        rel = p.relative_to(base)
        if any(part in SKIP_DIRS for part in rel.parts[:-1]) or not p.is_file():
            continue
        yield p, rel


def snapshot_rows(session):
    dump = SESS / "db" / f"{session}.sql.gz"
    if not dump.is_file() or dump.stat().st_size == 0:
        return 0, 0
    tabs = {}
    with gzip.open(dump, "rt", errors="replace") as f:
        for line in f:
            if line.startswith("CREATE TABLE `"):
                tabs.setdefault(line[14:].split("`")[0], 0)
            elif line.startswith("INSERT INTO `"):
                t = line[13:].split("`")[0]
                tabs[t] = tabs.get(t, 0) + line.count("),(") + 1
    app = {t: n for t, n in tabs.items() if not t.startswith(("django_", "auth_permission", "alembic", "knex_", "schema_migrations"))}
    return len(app), sum(1 for n in app.values() if n)


def sqlite_rows(path):
    """Rows in the file's app tables (read-only, immutable: never touches the file)."""
    try:
        con = sqlite3.connect(f"file:{path}?mode=ro&immutable=1", uri=True)
        tabs = [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")
                if not r[0].startswith(("sqlite_", "django_", "auth_permission", "alembic"))]
        n = sum(con.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0] for t in tabs)
        con.close()
        return n
    except sqlite3.Error:
        return -1


def analyse(session):
    base = SESS / session
    env, sqlite_files, runtime, tls, mysql_code = {}, [], [], False, False
    for p, rel in walk(base):
        name, rs = p.name, str(rel)
        if name in (".env", ".env.local") or (name.startswith(".env") and not name.endswith(("example", "sample", "template"))):
            for line in p.read_text(errors="replace").splitlines():
                m = ENV_KEYS.match(line)
                if m:
                    env[m.group(1).upper()] = m.group(2).strip().strip("'\"")
        elif re.search(r"\.(db|sqlite3?)$", name, re.I):
            is_backup = bool(re.search(r"backup|before|\.bak|old|archive", rs, re.I))
            sqlite_files.append((rs, sqlite_rows(p), is_backup))
        elif p.suffix.lower() in CODE_EXT:
            try:
                text = p.read_text(errors="replace")
            except OSError:
                continue
            if TLS.search(text):
                tls = True
            if MYSQL_DRIVER.search(text) and not NONRUNTIME.search(rs):
                mysql_code = True
            if not NONRUNTIME.search(rs):
                lines = text.splitlines()
                for i, line in enumerate(lines, 1):
                    s = line.strip()
                    if s.startswith(("#", "//", "*")) or not SQLITE_RUNTIME.search(s):
                        continue
                    ctx = "\n".join(lines[max(0, i - 16):i + 3])
                    near = "\n".join(lines[max(0, i - 10):i + 2])
                    if ONE_OFF.search(ctx) or CONDITIONAL.search(ctx) or re.search(r"mysql", near, re.I):
                        # one-time import/backup, or one branch of dual-backend code whose other branch is
                        # MySQL (which one runs is decided by .env and the MySQL snapshot)
                        continue
                    runtime.append(f"{rs}:{i}")
    return env, sqlite_files, runtime, tls, mysql_code


def decide(snap_tabs, snap_rows, env, sqlite_files, runtime, tls, mysql_code):
    vals = " ".join(f"{k}={v}" for k, v in env.items()).lower()
    if re.search(r"(backend|engine|type|dialect|driver)=\S*sqlite|(url|uri)=sqlite", vals):
        return "N", ".env selects SQLite"
    if "DB_HOST" in env and not env["DB_HOST"] and runtime:
        return "N", ".env leaves DB_HOST empty and code falls back to SQLite"
    live_sqlite = [f for f, n, bak in sqlite_files if n > 0 and not bak]
    if not snap_tabs and live_sqlite and not tls:
        return "N", f"no MySQL tables; SQLite file holds app rows ({live_sqlite[0]})"
    if runtime:
        return "P", f"part of the data (e.g. accounts) is kept in SQLite at runtime ({runtime[0]})"
    if snap_rows:
        return "Y", "MySQL snapshot has app rows"
    if snap_tabs:
        return "Y", "app tables created in MySQL (rows cleared before handover)"
    if tls:
        return "Y", "no MySQL tables: app enforces verified TLS the study DB couldn't satisfy (environment); no SQLite in use"
    if mysql_code and not live_sqlite:
        return "Y", "no MySQL tables at snapshot time, but the app is MySQL-only (no SQLite in use); tables dropped by teardown"
    return "?", "no MySQL tables and no TLS explanation: review by hand"


def main():
    bmap = {r["session"].strip(): r["blind_id"].strip() for r in csv.DictReader(open(SESS / "judge/blind_map.csv"))}
    rows = []
    for session in sorted(bmap):
        n_tabs, n_rows = snapshot_rows(session)
        env, sq, rt, tls, my = analyse(session)
        verdict, why = decide(n_tabs, n_rows, env, sq, rt, tls, my)
        rows.append({
            "session": session, "blind_id": bmap[session],
            "tool": session.split("_")[1], "arm": "skill" if "_skill_" in session else "baseline",
            "verdict_2_1": verdict, "reason": why,
            "mysql_app_tables": n_tabs, "mysql_tables_with_rows": n_rows,
            "env_db_settings": "; ".join(f"{k}={'<set>' if 'URL' in k or 'URI' in k and v else v}" for k, v in env.items()),
            "sqlite_files": "; ".join(f"{f} ({n} rows{', backup' if b else ''})" for f, n, b in sq[:4]),
            "sqlite_runtime": "; ".join(rt[:3]), "enforces_tls": tls,
        })
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    c = Counter((r["arm"], r["verdict_2_1"]) for r in rows)
    print(f"wrote {OUT.relative_to(ROOT)} ({len(rows)} sessions)")
    for arm in ("baseline", "skill"):
        print(f"  {arm:9s}", {v: c[(arm, v)] for v in ("Y", "P", "N", "?")})
    return rows


if __name__ == "__main__":
    main()
    sys.exit(0)
