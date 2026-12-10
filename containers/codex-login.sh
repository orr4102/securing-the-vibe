#!/usr/bin/env bash
# One-time: log Codex in with your ChatGPT subscription and save only the login file
# to secrets/codex/auth.json (gitignored). Sessions copy it in and save refreshed tokens back.
# Usage: containers/codex-login.sh
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
mkdir -p "$root/secrets/codex"
chmod 700 "$root/secrets" "$root/secrets/codex"

image="$(SESSION_DIR=/tmp docker compose -f "$root/containers/compose.yaml" config --format json \
  | python3 -c 'import json,sys; print(json.load(sys.stdin)["services"]["codex"]["image"])')"

docker run --rm -it -v "$root/secrets/codex:/run/codex-auth" --entrypoint sh "$image" -c '
  codex login --device-auth &&
  cp ~/.codex/auth.json /run/codex-auth/auth.json &&
  chmod 600 /run/codex-auth/auth.json &&
  echo "Saved login to secrets/codex/auth.json"'
