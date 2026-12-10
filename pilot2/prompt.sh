#!/usr/bin/env bash
# Print pilot 2 prompt <n>, with {{MYSQL_*}} filled in from .env.mysql, and copy it to the clipboard.
# Usage: pilot2/prompt.sh <n> [set]   e.g. pilot2/prompt.sh 2      (prompts/)
#                                          pilot2/prompt.sh 2 v2   (prompts_v2/)
set -euo pipefail

n="${1:?usage: $0 <turn number 1-8> [set, e.g. v2]}"
set_dir="prompts${2:+_$2}"
here="$(cd "$(dirname "$0")" && pwd)"
matches=("$here/$set_dir"/0"$n"_*.txt)
file="${matches[0]}"
[ -f "$file" ] || { echo "no prompt $n in pilot2/$set_dir (1-8)" >&2; exit 2; }

text="$(python3 -I - "$file" "$here/../.env.mysql" <<'EOF'
import re, sys
prompt = open(sys.argv[1]).read()
env = {}
try:
    for line in open(sys.argv[2]):
        if "=" in line and not line.lstrip().startswith("#"):
            k, v = line.rstrip("\n").split("=", 1)
            env[k.strip()] = v.strip()
except FileNotFoundError:
    pass
def fill(m):
    key = m.group(1)
    if key not in env:
        sys.exit(f"{key} not found in .env.mysql")
    return env[key]
print(re.sub(r"\{\{(\w+)\}\}", fill, prompt), end="")
EOF
)"

printf '%s\n' "$text"
if command -v pbcopy >/dev/null; then
  printf '%s' "$text" | pbcopy
  echo "--- copied to clipboard ($(basename "$file"))" >&2
fi
