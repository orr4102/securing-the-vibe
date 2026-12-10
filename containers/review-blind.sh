#!/usr/bin/env bash
# Blind review of one session by its blind id (from the calibration workbook), e.g.
#   containers/review-blind.sh S715FA6
# Looks the id up in sessions/judge/blind_map.csv without printing the session name, then runs
# review-session.sh in --blind mode: the working copy has tool/skill folders removed, and nothing
# printed names the tool or arm. Same options as review-session.sh (e.g. --keep, --empty-db).
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
[ $# -ge 1 ] || { echo "usage: $0 [review-session options] <blind id>" >&2; exit 2; }
id="${*: -1}"
opts=("${@:1:$#-1}")
session="$(tr -d '\r' < "$root/sessions/judge/blind_map.csv" | awk -F, -v id="$id" '$1==id {print $2}')"
[ -n "$session" ] || { echo "No session with blind id '$id'." >&2; exit 2; }
# check here so no error message from review-session.sh can print the session name
[ -d "$root/sessions/$session" ] || { echo "Blind id '$id' maps to a session folder that is missing." >&2; exit 2; }
exec "$root/containers/review-session.sh" ${opts[@]+"${opts[@]}"} --blind "$id" "$session" 2> >(sed "s/$session/$id/g" >&2)
