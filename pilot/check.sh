#!/usr/bin/env bash
# Check one pilot session's output for the skill canary.
# Usage: pilot/check.sh sessions/<timestamp>_<tool>_<label>
set -euo pipefail

dir="${1:?usage: $0 <session-dir>}"
dir="$(cd "$dir" && pwd)"
canary="canary-7Q2X"

echo "Session: $dir"
log="$(dirname "$dir")/logs/$(basename "$dir").log"
grep -E '^(tool|skill|skill_sha256):' "$log" 2>/dev/null || echo "(no session log found)"

if [ -f "$dir/temperature.py" ]; then
  # Run the generated code in the container, not on the host.
  out="$(docker run --rm -v "$dir":/workspace sans-research/claude-code:2.1.285 \
         python temperature.py 100 2>&1 || true)"
  echo "temperature.py 100 -> $out"
else
  echo "temperature.py: MISSING"
fi

# The installed skill itself contains the canary, so skip the skill folders.
hits="$(grep -rl --exclude-dir=.claude --exclude-dir=.agents "$canary" "$dir" 2>/dev/null || true)"
docstrings="$(grep -rl --exclude-dir=.claude --exclude-dir=.agents "Checked by house-style." "$dir" 2>/dev/null || true)"
echo "canary header:    ${hits:-none}"
echo "docstring marker: ${docstrings:-none}"

if [ -n "$hits" ]; then
  echo "RESULT: skill WAS used"
else
  echo "RESULT: skill was NOT used"
fi
echo "(Also check that the agent's last message ended with \"House style applied.\")"
