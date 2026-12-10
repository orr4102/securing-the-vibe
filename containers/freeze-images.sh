#!/usr/bin/env bash
# Freeze the session images: build them for both architectures, push to a private GitHub Container Registry namespace,
# record each image's digest, and pin compose.yaml to those digests. Run once, from any laptop, between experiments.
# (Same steps as "Freezing the images for the experiment" in containers/README.md, in one script.)
#
# Usage: containers/freeze-images.sh <github-user> [token-file]
#   token-file  a classic GitHub personal access token with the write:packages scope
#               (default: secrets/github-write-packages.txt, gitignored). It is passed to `docker login` on stdin and never printed.
#
# It refuses to run if the image inputs (Dockerfile, docker-bake.hcl, claude-code/, codex/) differ from the last git commit,
# so every frozen image corresponds to a commit. It writes containers/image-digests.txt (commit it) and edits compose.yaml.
set -euo pipefail

usage="usage: $0 <github-user> [token-file]"
user="$(printf %s "${1:?$usage}" | tr '[:upper:]' '[:lower:]')"   # registry names must be lower case
root="$(cd "$(dirname "$0")/.." && pwd)"
token_file="${2:-$root/secrets/github-write-packages.txt}"
cd "$root"

[ -s "$token_file" ] || { echo "Token file is missing or empty: $token_file" >&2; exit 2; }
if ! git diff --quiet HEAD -- containers/Dockerfile containers/docker-bake.hcl containers/claude-code containers/codex; then
  echo "Image inputs differ from the last commit. Commit them first, so the frozen images match a commit:" >&2
  git status --short -- containers/Dockerfile containers/docker-bake.hcl containers/claude-code containers/codex >&2
  exit 2
fi
if grep -q "ghcr.io/" containers/compose.yaml; then
  echo "compose.yaml already points at a registry. To re-freeze on purpose, restore the local image names first." >&2
  exit 2
fi
commit="$(git rev-parse HEAD)"
registry="ghcr.io/$user/sans-research"

echo "Logging in to ghcr.io as $user..."
tr -d '[:space:]' < "$token_file" | docker login ghcr.io -u "$user" --password-stdin

echo "Building linux/amd64 + linux/arm64 and pushing to $registry (the amd64 half is emulated on Apple silicon; this takes a while)..."
export REGISTRY="$registry"
docker buildx bake -f containers/docker-bake.hcl --set '*.platform=linux/amd64,linux/arm64' --push

# The tags the bake file just pushed, e.g. ghcr.io/<user>/sans-research/claude-code:2.1.285
tags="$(docker buildx bake -f containers/docker-bake.hcl --print \
  | python3 -c 'import json,sys; [print(t["tags"][0]) for t in json.load(sys.stdin)["target"].values() if "tags" in t]')"

digests="$root/containers/image-digests.txt"
{
  echo "# Frozen session images, pushed $(date -u +%Y-%m-%dT%H:%M:%SZ) from git commit $commit"
  echo "# One digest per image covers both architectures. Pull with: docker compose -f containers/compose.yaml pull"
} > "$digests"
for ref in $tags; do
  digest="$(docker buildx imagetools inspect "$ref" | awk '/^Digest:/ {print $2; exit}')"
  [ -n "$digest" ] || { echo "Couldn't read the digest of $ref" >&2; exit 1; }
  echo "$ref@$digest" >> "$digests"
  echo "$ref@$digest"
  docker buildx imagetools inspect "$ref" | awk '/Platform:/ {print "    " $0}'
done

# Pin compose.yaml: sans-research/<tool>:<version>  ->  ghcr.io/<user>/sans-research/<tool>:<version>@sha256:...
python3 - "$digests" "$root/containers/compose.yaml" <<'EOF'
import re, sys
digests, compose = sys.argv[1], sys.argv[2]
pinned = {}
for line in open(digests):
    if line.startswith("#") or not line.strip():
        continue
    ref = line.strip()
    pinned[re.search(r"/sans-research/([\w-]+):", ref).group(1)] = ref
text = open(compose).read()
for tool, ref in pinned.items():
    text, n = re.subn(rf"image: sans-research/{re.escape(tool)}:[\w.]+", f"image: {ref}", text)
    if n != 1:
        sys.exit(f"expected exactly one local image line for {tool} in compose.yaml, found {n}")
open(compose, "w").write(text)
EOF
echo
git --no-pager diff --stat -- containers/compose.yaml
echo
echo "Frozen. Next: record the digests in the design log, commit containers/compose.yaml and containers/image-digests.txt,"
echo "then on every laptop: docker login ghcr.io (a token with read:packages), docker compose -f containers/compose.yaml pull"
echo "(prefix SESSION_DIR=/tmp if compose asks for it). Do not rebuild images locally after this."
