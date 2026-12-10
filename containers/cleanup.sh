#!/usr/bin/env bash
# Remove leftover session containers and networks (from crashed or closed sessions).
# Sessions that are still running (their run-session.sh process is alive) are left alone.
# Session folders and logs in sessions/ are left alone.
# Usage: containers/cleanup.sh          leftovers only
#        containers/cleanup.sh --all    also stop sessions that are still running
set -euo pipefail

force=false
[ "${1:-}" = "--all" ] && force=true

projects="$(docker ps -a --format '{{.Label "com.docker.compose.project"}}' | grep -E '^(session|review)-' | sort -u || true)"
if [ -z "$projects" ]; then
  echo "No leftover sessions."
  exit 0
fi
for p in $projects; do
  pid="${p#*-}"   # run-session.sh / review-session.sh name their compose project after their own process id
  if ! $force && ps -p "$pid" -o command= 2>/dev/null | grep -q -E 'run-session.sh|review-session.sh'; then
    echo "Skipping $p (still running; use --all to remove it)"
    continue
  fi
  echo "Removing $p"
  docker ps -aq --filter "label=com.docker.compose.project=$p" | xargs docker rm -f >/dev/null
  docker network rm "${p}_default" >/dev/null 2>&1 || true
done
