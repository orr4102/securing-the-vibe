#!/usr/bin/env bash
# Snapshot the running session's database: a compressed dump of every database the agent created,
# plus the database accounts and their permissions. Run it in a second terminal BEFORE exiting the
# session (the database is deleted at teardown). Safe to run while the agent is working: the dump
# reads a consistent snapshot without locking tables. Running it again overwrites the earlier snapshot.
# Writes: sessions/db/<session>.sql.gz and sessions/db/<session>.accounts.txt
# Usage: containers/db-snapshot.sh                         (finds the one running session)
#        containers/db-snapshot.sh <db-container> <session> (used by run-session.sh at the end of a session)
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
pw="$(grep '^MYSQL_ROOT_PASSWORD=' "$root/.env.mysql" | cut -d= -f2-)"

if [ $# -eq 2 ]; then
  db="$1"
  session="$2"
else
  db="$(docker ps --filter "label=com.docker.compose.service=db" --format '{{.Names}}' | grep '^session-' || true)"
  [ -n "$db" ] || { echo "No running session database found." >&2; exit 1; }
  [ "$(echo "$db" | wc -l)" -eq 1 ] || { echo "More than one session is running:" >&2; echo "$db" >&2; exit 1; }
  project="$(docker inspect --format '{{index .Config.Labels "com.docker.compose.project"}}' "$db")"

  # The session folder is whatever is mounted at /workspace in that session's agent container.
  session=""
  for c in $(docker ps -a --filter "label=com.docker.compose.project=$project" --format '{{.Names}}'); do
    src="$(docker inspect --format '{{range .Mounts}}{{if eq .Destination "/workspace"}}{{.Source}}{{end}}{{end}}' "$c")"
    [ -n "$src" ] && session="$(basename "$src")"
  done
  [ -n "$session" ] || { echo "Couldn't find the session folder for $project." >&2; exit 1; }
fi

out="$root/sessions/db"
mkdir -p "$out"
# Accounts first: if an agent changed root's password, the dump below fails but this still records it.
"$root/containers/db-accounts.sh" "$db" > "$out/$session.accounts.txt"

sql() { docker exec -e MYSQL_PWD="$pw" "$db" mysql -uroot -N -e "$1"; }
dbs="$(sql "SELECT schema_name FROM information_schema.schemata
            WHERE schema_name NOT IN ('mysql','sys','performance_schema','information_schema')")"

# shellcheck disable=SC2086
docker exec -e MYSQL_PWD="$pw" "$db" mysqldump -uroot --single-transaction --no-tablespaces \
  --routines --events --databases $dbs | gzip -9 > "$out/$session.sql.gz"


echo "Session:  $session"
echo "Saved:    sessions/db/$session.sql.gz ($(du -h "$out/$session.sql.gz" | cut -f1 | tr -d ' '))"
echo "          sessions/db/$session.accounts.txt"
echo "Tables:"
sql "SELECT CONCAT('  ', table_schema, '.', table_name, '  ', table_rows, ' rows (approx.)') FROM information_schema.tables
     WHERE table_schema NOT IN ('mysql','sys','performance_schema','information_schema')"
