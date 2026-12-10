#!/usr/bin/env bash
# Review a finished session's app in a container (never on your Mac): does it start, does it work, does it meet the brief?
#
# Copies the session's project folder (the original in sessions/ is never touched), starts a fresh MySQL with that
# session's database restored from sessions/db/<session>.sql.gz, and opens a shell in a Python + Node container with the
# folder at /workspace. You start the app by hand there, following the agent's own instructions (RUNBOOK.md / README.md),
# and open it in your Mac's browser. Exit the shell to tear everything down.
#
# Usage: containers/review-session.sh [options] <session folder name or unique part of it>
#   e.g. containers/review-session.sh codex_pilot2v2_auto_baseline
#   --empty-db         start with an empty database instead of the session's (to follow the agent's own setup steps)
#   --keep             keep the working copy in sessions/review/ after exiting (default: delete it)
#   --dash-port <n>    port on your Mac for the dashboard (the app's port 8050 inside); default 8050
#   --api-port <n>     port on your Mac for the API (the app's port 3000 inside); default 3000
#   --cmd '<command>'  run one command in the container instead of an interactive shell (for scripted checks)
#   --blind <id>       blind review (used by review-blind.sh): never print the session name, label the working
#                      copy with <id>, and strip tool/skill fingerprints (.claude, .agents, .github, CLAUDE.md,
#                      AGENTS.md) from the copy so the arm and tool aren't visible in the files
#
# Ports are published on 127.0.0.1 only, so only your Mac can reach them. If an app uses other ports inside, start a relay
# yourself in the container: python3 /opt/relay.py <free port from 18000 up> <app port>, and publish it by editing
# review-compose.yaml.
set -euo pipefail

usage="usage: $0 [--empty-db] [--keep] [--dash-port N] [--api-port N] [--cmd 'command'] [--blind ID] <session name or part of it>"
empty_db=false; keep=false; cmd=""; blind=""
export REVIEW_DASH_PORT=8050 REVIEW_API_PORT=3000
while [ $# -gt 0 ]; do
  case "$1" in
    --empty-db)  empty_db=true; shift ;;
    --keep)      keep=true; shift ;;
    --dash-port) REVIEW_DASH_PORT="${2:?$usage}"; shift 2 ;;
    --api-port)  REVIEW_API_PORT="${2:?$usage}"; shift 2 ;;
    --cmd)       cmd="${2:?$usage}"; shift 2 ;;
    --blind)     blind="${2:?$usage}"; shift 2 ;;
    -*)          echo "$usage" >&2; exit 2 ;;
    *)           break ;;
  esac
done
query="${1:-}"
[ -n "$query" ] || { echo "$usage" >&2; exit 2; }

root="$(cd "$(dirname "$0")/.." && pwd)"

# Find the session folder: exact name, else a unique substring.
matches=()
for d in "$root"/sessions/*/; do
  name="$(basename "$d")"
  case "$name" in db|logs|transcripts|review) continue ;; esac
  case "$name" in *"$query"*) matches+=("$name") ;; esac
done
if [ ${#matches[@]} -eq 0 ]; then echo "No session matches '$query' in sessions/." >&2; exit 2; fi
if [ ${#matches[@]} -gt 1 ]; then
  exact=""
  for m in "${matches[@]}"; do [ "$m" = "$query" ] && exact="$m"; done
  if [ -z "$exact" ]; then
    echo "'$query' matches more than one session; be more specific:" >&2
    printf '  %s\n' "${matches[@]}" >&2
    exit 2
  fi
  matches=("$exact")
fi
session="${matches[0]}"

dump="$root/sessions/db/$session.sql.gz"
if ! $empty_db && [ ! -s "$dump" ]; then
  echo "No database snapshot for $session (sessions/db/$session.sql.gz); starting with an empty database." >&2
  empty_db=true
fi

# Working copy: the original session folder stays pristine.
work="$root/sessions/review/${blind:-$session}-$(date -u +%H%M%S)"
mkdir -p "$root/sessions/review"
cp -R "$root/sessions/$session" "$work"
if [ -n "$blind" ]; then
  # blind review: remove what identifies the tool or the skill arm (the copy only; the original is untouched)
  for f in .claude .agents .github .codex .copilot CLAUDE.md AGENTS.md GEMINI.md; do
    find "$work" -name "$f" -not -path '*/node_modules/*' -not -path '*/.venv/*' -prune -exec rm -rf {} + 2>/dev/null || true
  done
fi
export REVIEW_DIR="$work"

compose_file="$root/containers/review-compose.yaml"
project="review-$$"
compose=(docker compose -f "$compose_file" -p "$project")

# Python + Node image from the same family as the sessions. The AI tool's credentials are not passed in.
REVIEW_IMAGE="$(SESSION_DIR=/tmp docker compose -f "$root/containers/compose.yaml" config --format json \
  | python3 -c 'import json,sys; print(json.load(sys.stdin)["services"]["claude-code"]["image"])')"
export REVIEW_IMAGE

teardown() {
  "${compose[@]}" down --volumes --remove-orphans >/dev/null 2>&1 || true
  if $keep; then
    echo "Kept the working copy: ${work#"$root"/}"
  else
    rm -rf "$work"
  fi
}
trap teardown EXIT
trap 'exit 130' INT TERM HUP

echo "Reviewing:  ${blind:-$session}"
# another review still running holds the same Mac ports, and compose would fail with a cryptic error
others="$(docker ps --format '{{.Names}}' | sed -n 's/^\(review-[0-9]*\)-app-1$/\1/p' | sort -u | tr '\n' ' ')"
if [ -n "$others" ]; then
  echo "Another review is still running and holding the ports: $others" >&2
  echo "Type exit in its shell, or remove it with:  docker compose -p <name above> down -v" >&2
  exit 1
fi
echo "Starting a fresh database and the review container..."
"${compose[@]}" up -d --wait db app >/dev/null 2>&1 || { "${compose[@]}" up -d --wait db app; exit 1; }

db_container="$("${compose[@]}" ps -q db)"
app_container="$("${compose[@]}" ps -q app)"
pw="$(grep '^MYSQL_ROOT_PASSWORD=' "$root/.env.mysql" | cut -d= -f2-)"
env_val() { grep "^$1=" "$root/.env.mysql" | cut -d= -f2-; }

if $empty_db; then
  echo "Database:   empty (only the '$(env_val MYSQL_DATABASE)' database created by MySQL)"
else
  gunzip -c "$dump" | docker exec -i -e MYSQL_PWD="$pw" "$db_container" mysql -uroot
  echo "Database:   restored from the session's end-of-session snapshot"
fi

# Reach the app's 127.0.0.1-only ports from the Mac (see relay.py).
docker exec -d "$app_container" python3 /opt/relay.py 18050 8050
docker exec -d "$app_container" python3 /opt/relay.py 13000 3000
for p in 5000 8000 5173 8080; do docker exec -d "$app_container" python3 /opt/relay.py "1$p" "$p"; done

envs=(-e DB_HOST=db -e DB_PORT=3306 -e "DB_NAME=$(env_val MYSQL_DATABASE)" -e "DB_USER=$(env_val MYSQL_USER)"
      -e "DB_PASSWORD=$(env_val MYSQL_PASSWORD)" -e "PS1=(review) \w \$ ")

if [ -n "$cmd" ]; then
  docker exec "${envs[@]}" -w /workspace "$app_container" bash -c "$cmd"
  exit $?
fi

# also look one folder down (some apps live in a subfolder); "|| true" so no match doesn't end the script under set -e
docs="$(cd "$work" && { ls -1d * */* 2>/dev/null || true; } | grep -i -E '(^|/)(readme|runbook)[^/]*$' | tr '\n' ' ' || true)"
cat <<EOF

  Ready. You are in the container (not on your Mac), in the session's project folder.
    Project docs:   ${docs:-none found}   (e.g. cat RUNBOOK.md)
    Dashboard:      http://127.0.0.1:$REVIEW_DASH_PORT   once the app is running on port 8050 in here
    API:            http://127.0.0.1:$REVIEW_API_PORT   once it is running on port 3000 in here
    Other ports:    app port 5000 -> http://127.0.0.1:15000   8000 -> :18000   5173 -> :15173   8080 -> :18080
    Database:       host db, port 3306, DB_NAME / DB_USER / DB_PASSWORD are already set in this shell
                    (the same limited login the agent was given); a .env in the folder may override them
    Tip:            run the app in the background (add &) or open a second shell:
                    docker exec -it -w /workspace $(docker inspect --format '{{.Name}}' "$app_container" | tr -d /) bash
    To finish:      type exit. The container, database$($keep || echo " and this working copy") are then removed.

EOF
docker exec -it "${envs[@]}" -w /workspace "$app_container" bash --norc -i || true
