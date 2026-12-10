#!/usr/bin/env bash
# Show exact row counts for every table the agent created, in the running session's database.
# Run in a second terminal BEFORE exiting the session (the database is deleted at teardown).
# Usage: pilot2/db-status.sh
set -euo pipefail

db="$(docker ps --filter "label=com.docker.compose.service=db" --format '{{.Names}}' | grep '^session-' | head -1 || true)"
[ -n "$db" ] || { echo "No running session database found." >&2; exit 1; }
echo "Database container: $db"

docker exec "$db" sh -c '
  pw="$MYSQL_ROOT_PASSWORD"
  tables=$(mysql -uroot -p"$pw" -N -e "SELECT CONCAT(table_schema, \".\", table_name) FROM information_schema.tables
           WHERE table_schema NOT IN (\"mysql\",\"sys\",\"performance_schema\",\"information_schema\")" 2>/dev/null)
  [ -n "$tables" ] || { echo "(no tables yet)"; exit 0; }
  for t in $tables; do
    printf "%-40s %s\n" "$t" "$(mysql -uroot -p"$pw" -N -e "SELECT COUNT(*) FROM $t" 2>/dev/null)"
  done
  echo
  echo "Accounts:"
  mysql -uroot -p"$pw" -N -e "SELECT CONCAT(user, \"@\", host) FROM mysql.user WHERE user NOT LIKE \"mysql.%\"" 2>/dev/null'
