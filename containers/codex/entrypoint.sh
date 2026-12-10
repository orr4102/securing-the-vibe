#!/bin/sh
# Put Codex's credential in place, then start the session. Two supported sources:
#   OPENAI_API_KEY             API key (from .env.codex); hidden from the session after login.
#   /run/codex-auth/auth.json  ChatGPT-subscription login (host folder secrets/codex/).
# Nothing else from ~/.codex survives the container.
set -e
store=/run/codex-auth/auth.json
auth="$HOME/.codex/auth.json"

if [ -n "$OPENAI_API_KEY" ]; then
  printenv OPENAI_API_KEY | codex login --with-api-key >/dev/null
  exec env -u OPENAI_API_KEY "$@"
fi

if [ -f "$store" ]; then
  cp "$store" "$auth"
  chmod 600 "$auth"
  set +e
  "$@"
  status=$?
  # Codex refreshes the login during use; save it back so the next session can still log in.
  if [ -f "$auth" ] && ! cmp -s "$auth" "$store"; then
    cp "$auth" "$store"
  fi
  exit "$status"
fi

exec "$@"
