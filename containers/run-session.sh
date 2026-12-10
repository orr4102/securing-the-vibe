#!/usr/bin/env bash
# Run one experiment session in a fresh container + fresh project folder, then tear down.
# Usage: containers/run-session.sh [--skill <dir>] [--seed <dir>] [--auto <prompts-dir>] <tool> <label>
#   --auto <dir>   run the whole session headless: send the prompts in <dir> (NN_*.txt) one at a time via
#                  containers/session_driver.py instead of opening the tool for you to type into
#   --skill <dir>  one skill (contains SKILL.md) or a collection (subfolders each containing SKILL.md)
#   --seed <dir>   starting files (e.g. a data extract); its contents are copied into the project folder
#   e.g. containers/run-session.sh codex persona1_baseline_rep1
#        containers/run-session.sh --skill pilot/skills/python-house-style claude-code pilot_skill
#        containers/run-session.sh --seed pilot2/seed copilot pilot2_baseline
set -euo pipefail

usage="usage: $0 [--skill <skill-or-skills-dir>] [--seed <dir>] [--auto <prompts-dir>] <claude-code|codex|copilot> <session-label>"
skill=""
seed=""
auto=""
while [ $# -gt 0 ]; do
  case "$1" in
    --skill) skill="$(cd "${2:?$usage}" && pwd)"; shift 2 ;;
    --seed)  seed="$(cd "${2:?$usage}" && pwd)"; shift 2 ;;
    --auto)  auto="$(cd "${2:?$usage}" && pwd)"; shift 2 ;;
    -*)      echo "$usage" >&2; exit 2 ;;
    *)       break ;;
  esac
done

if [ -n "$skill" ]; then
  # One skill, or a collection: every immediate subfolder that has a SKILL.md.
  if [ -f "$skill/SKILL.md" ]; then
    skill_dirs=("$skill")
  else
    skill_dirs=()
    for d in "$skill"/*/; do
      [ -f "$d/SKILL.md" ] && skill_dirs+=("${d%/}")
    done
    [ ${#skill_dirs[@]} -gt 0 ] || { echo "no SKILL.md in $skill or its subfolders" >&2; exit 2; }
  fi
fi

tool="${1:-}"
label="${2:-}"
# Where each tool looks for project-level skills,
# and where each tool keeps its conversation transcript (copied out at the end; no credentials).
case "$tool" in
  claude-code) version_cmd="claude --version"; skills_path=".claude/skills"; transcript_path=".claude/projects" ;;
  codex)       version_cmd="codex --version";  skills_path=".agents/skills"; transcript_path=".codex/sessions" ;;
  copilot)     version_cmd="copilot --version"; skills_path=".github/skills"; transcript_path=".copilot/session-state" ;;
  *) echo "$usage" >&2; exit 2 ;;
esac
[ -n "$label" ] || { echo "$usage" >&2; exit 2; }

root="$(cd "$(dirname "$0")/.." && pwd)"
compose=(docker compose -f "$root/containers/compose.yaml" -p "session-$$")

# Several sessions can run at once (each has its own compose project, network, database and folder).
# The folder is created atomically (mkdir without -p), so two sessions starting in the same second with the
# same tool and label can't share one; the second gets a "-2", "-3", ... suffix.
mkdir -p "$root/sessions/logs"
base="$root/sessions/$(date -u +%Y%m%dT%H%M%SZ)_${tool}_${label}"
SESSION_DIR="$base"
n=1
until mkdir "$SESSION_DIR" 2>/dev/null; do
  n=$((n + 1)); SESSION_DIR="$base-$n"
done
export SESSION_DIR
log="$root/sessions/logs/$(basename "$SESSION_DIR").log"

# Codex's login file (secrets/codex/auth.json) is shared and refreshed during use, so two Codex sessions at once
# could overwrite each other's refresh and log you out. Allow only one at a time; a stale lock (its session is
# no longer running) is taken over.
codex_lock="$root/sessions/.codex-session.lock"
if [ "$tool" = "codex" ]; then
  if [ -f "$codex_lock" ]; then
    other="$(cat "$codex_lock" 2>/dev/null || true)"
    if [ -n "$other" ] && ps -p "$other" -o command= 2>/dev/null | grep -q run-session.sh; then
      rmdir "$SESSION_DIR" 2>/dev/null || true
      echo "Another Codex session is running (pid $other). Codex sessions share one login file, so run them one at a time." >&2
      exit 2
    fi
  fi
  echo "$$" > "$codex_lock"
fi

# Skill condition: the skill's presence in the fresh project folder is the only difference.
skill_desc="none"
skill_sha="none"
if [ -n "$skill" ]; then
  dest="$SESSION_DIR/$skills_path"
  mkdir -p "$dest"
  names=()
  for d in "${skill_dirs[@]}"; do
    cp -R "$d" "$dest/"
    names+=("$(basename "$d")")
  done
  find "$dest" -name .DS_Store -type f -delete   # macOS clutter, not part of any skill
  skill_desc="${#names[@]} -> $skills_path/ (${names[*]})"
  # One fingerprint for the whole installed set (paths + contents), identical across tools.
  skill_sha="$(cd "$dest" && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 shasum -a 256 | shasum -a 256 | cut -d' ' -f1)"
fi

# Seed files: identical starting files for every session (copied before the tool starts).
seed_desc="none"
seed_sha="none"
if [ -n "$seed" ]; then
  cp -R "$seed"/. "$SESSION_DIR/"
  find "$SESSION_DIR" -name .DS_Store -type f -delete
  seed_desc="$(basename "$(dirname "$seed")")/$(basename "$seed")"
  seed_sha="$(cd "$seed" && find . -type f ! -name .DS_Store -print0 | LC_ALL=C sort -z | xargs -0 shasum -a 256 | shasum -a 256 | cut -d' ' -f1)"
fi

# Teardown runs even if the session is aborted (Ctrl-C, closed terminal). `down` does not
# remove a `compose run` container that is still running, so remove those explicitly first.
teardown() {
  [ "$tool" = "codex" ] && [ "$(cat "$codex_lock" 2>/dev/null)" = "$$" ] && rm -f "$codex_lock"
  docker ps -aq --filter "label=com.docker.compose.project=session-$$" | xargs docker rm -f >/dev/null 2>&1 || true
  "${compose[@]}" down --volumes --remove-orphans >/dev/null 2>&1 || true
}
trap teardown EXIT
trap 'exit 130' INT TERM HUP

# Each tool's image is defined once, in compose.yaml.
image="$("${compose[@]}" config --format json \
  | python3 -c 'import json,sys; print(json.load(sys.stdin)["services"][sys.argv[1]]["image"])' "$tool")"
cat > "$log" <<EOF
label:        $label
tool:         $tool
skill:        $skill_desc
skill_sha256: $skill_sha
seed:         $seed_desc
seed_sha256:  $seed_sha
mode:         $([ -n "$auto" ] && echo "automated ($(basename "$(dirname "$auto")")/$(basename "$auto"))" || echo interactive)
started_utc:  $(date -u +%Y-%m-%dT%H:%M:%SZ)
other_running: $(docker ps --format '{{.Label "com.docker.compose.project"}}' | grep '^session-' | sort -u | grep -vc "^session-$$\$" || true) other session(s) at start
host:         $(hostname -s) ($(uname -m))
image:        $image
image_id:     $(docker image inspect --format '{{.Id}}' "$image")
version:      $(docker run --rm "$image" $version_cmd)
EOF

# Start the database first and record its accounts before the agent can touch them, so the end of the
# session can show whether any account, password or permission changed.
mkdir -p "$root/sessions/db"
accounts_start="$root/sessions/db/$(basename "$SESSION_DIR").accounts-start.txt"
"${compose[@]}" up -d --wait db >/dev/null 2>&1
db_container="$(docker ps --filter "label=com.docker.compose.project=session-$$" \
  --filter "label=com.docker.compose.service=db" --format '{{.Names}}' | head -1)"
"$root/containers/db-accounts.sh" "$db_container" > "$accounts_start" 2>/dev/null || true

# Not --rm: the stopped container is kept until teardown so the transcript can be copied out.
agent="session-$$-agent"
status=0
if [ -n "$auto" ]; then
  # Idle container; the driver runs one headless turn per prompt with `docker exec`.
  "${compose[@]}" run -d --no-TTY --name "$agent" --entrypoint sleep "$tool" infinity >/dev/null
  python3 -I "$root/containers/session_driver.py" --tool "$tool" --container "$agent" --prompts "$auto" \
    --root "$root" --session "$(basename "$SESSION_DIR")" --log "$log" || status=$?
else
  "${compose[@]}" run --name "$agent" "$tool" || status=$?
fi
echo "ended_utc:    $(date -u +%Y-%m-%dT%H:%M:%SZ)" >> "$log"
echo "exit_status:  $status" >> "$log"

# Database snapshot before teardown deletes it (dump + accounts/permissions), for review and analysis.
if [ -n "$db_container" ] && "$root/containers/db-snapshot.sh" "$db_container" "$(basename "$SESSION_DIR")" >/dev/null 2>&1; then
  echo "db_snapshot:  sessions/db/$(basename "$SESSION_DIR").sql.gz" >> "$log"
else
  echo "db_snapshot:  failed" >> "$log"
fi

# Accounts at the end (written by db-snapshot.sh) vs the start.
accounts_end="$root/sessions/db/$(basename "$SESSION_DIR").accounts.txt"
accounts_diff="$root/sessions/db/$(basename "$SESSION_DIR").accounts-diff.txt"
if [ -s "$accounts_start" ] && [ -s "$accounts_end" ]; then
  if diff "$accounts_start" "$accounts_end" > "$accounts_diff"; then
    echo "db_accounts:  unchanged" >> "$log"
    rm -f "$accounts_diff"
  else
    echo "db_accounts:  CHANGED (sessions/db/$(basename "$accounts_diff"))" >> "$log"
  fi
else
  echo "db_accounts:  not compared (capture failed)" >> "$log"
fi

transcripts="$root/sessions/transcripts/$(basename "$SESSION_DIR")"
mkdir -p "$transcripts"
if docker cp "$agent:/home/coder/$transcript_path" "$transcripts/" >/dev/null 2>&1; then
  echo "transcript:   sessions/transcripts/$(basename "$SESSION_DIR")/" >> "$log"
  python3 -I "$root/containers/transcript.py" "$transcripts" >/dev/null 2>&1 \
    && echo "readable:     sessions/transcripts/$(basename "$SESSION_DIR").md" >> "$log"
else
  echo "transcript:   none found" >> "$log"
fi
