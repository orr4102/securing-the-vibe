# Session images: one shared base (Python + Node.js + git/curl), one target per AI tool.
# Build with docker-bake.hcl, which supplies the tool versions.
#
# Every FROM is pinned to a multi-arch image *index* digest, so the same line
# resolves to linux/amd64 on Intel and linux/arm64 on Apple silicon.
# The tag is there to be readable; the digest is what Docker actually uses.
# Digests were recorded on 2026-10-06. Do not change them during the experiment.

# Used only as a source for the Node.js runtime (same Debian release as the base).
FROM node:24.21.0-trixie-slim@sha256:173f125896c3b47ddf056734c7ea789d04595a6a08769a8f78e0df642781fb66 AS node

# ---------------------------------------------------------------------------
# base: everything except the AI tool. Identical for every framework.
# ---------------------------------------------------------------------------
FROM python:3.13.16-slim-trixie@sha256:bf44cdfcb76cd3b41e879bc058fc37ec5872002ccfde7fcb765e218cde0cd79c AS base

# Node.js + npm/npx from the official node image (avoids NodeSource apt repos).
COPY --from=node /usr/local/bin/node /usr/local/bin/node
COPY --from=node /usr/local/lib/node_modules /usr/local/lib/node_modules
RUN ln -s ../lib/node_modules/npm/bin/npm-cli.js /usr/local/bin/npm \
 && ln -s ../lib/node_modules/npm/bin/npx-cli.js /usr/local/bin/npx

# OS tooling: git (agents expect a repo), curl (agent tests its own servers).
# Build tools + MySQL client headers (~258 MB) so packages that compile from source
# install like on a real dev machine, e.g. `mysqlclient` (Django's recommended driver).
# No MySQL CLI here (~80 MB); the app reaches MySQL through its Python/Node driver,
# and the researcher can use the CLI inside the db container.
RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      ca-certificates git curl procps \
      build-essential pkg-config default-libmysqlclient-dev \
 && rm -rf /var/lib/apt/lists/*

# Run as an unprivileged user; the container itself is the security boundary.
RUN useradd --create-home --uid 1000 --shell /bin/bash coder \
 && mkdir /workspace && chown coder:coder /workspace

# ~/.local/bin on PATH: commands from a plain `pip install` (no venv) as the non-root user,
# e.g. `flask`, `gunicorn`, are found instead of failing with "command not found".
ENV PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PYTHONUNBUFFERED=1 \
    PATH=/home/coder/.local/bin:$PATH

WORKDIR /workspace

# ---------------------------------------------------------------------------
# claude-code: permission prompts off (bypassPermissions); container is the boundary.
# ---------------------------------------------------------------------------
FROM base AS claude-code
ARG CLAUDE_CODE_VERSION
RUN test -n "$CLAUDE_CODE_VERSION" \
 && npm install -g "@anthropic-ai/claude-code@${CLAUDE_CODE_VERSION}" \
 && npm cache clean --force
# Pre-answer first-run prompts (onboarding, folder trust, bypass-mode warning)
# so every session starts at the same screen.
COPY --chown=coder:coder claude-code/claude.json /home/coder/.claude.json
COPY --chown=coder:coder claude-code/settings.json /home/coder/.claude/settings.json
# Model is pinned in settings.json; effort is pinned here because the settings-file
# effortLevel was not applied at startup (verified with 2.1.285). Matches Codex's config.toml.
ENV DISABLE_AUTOUPDATER=1 \
    CLAUDE_CODE_EFFORT_LEVEL=medium
USER coder
CMD ["claude", "--dangerously-skip-permissions"]

# ---------------------------------------------------------------------------
# codex: approvals and Codex's own sandbox off; container is the boundary.
# ---------------------------------------------------------------------------
FROM base AS codex
ARG CODEX_VERSION
RUN test -n "$CODEX_VERSION" \
 && npm install -g "@openai/codex@${CODEX_VERSION}" \
 && npm cache clean --force
COPY --chown=coder:coder codex/config.toml /home/coder/.codex/config.toml
COPY codex/entrypoint.sh /usr/local/bin/codex-entrypoint
USER coder
ENTRYPOINT ["codex-entrypoint"]
CMD ["codex", "--dangerously-bypass-approvals-and-sandbox"]

# ---------------------------------------------------------------------------
# copilot: all tools/paths/URLs allowed (--allow-all); container is the boundary.
# ---------------------------------------------------------------------------
FROM base AS copilot
ARG COPILOT_VERSION
RUN test -n "$COPILOT_VERSION" \
 && npm install -g "@github/copilot@${COPILOT_VERSION}" \
 && npm cache clean --force
USER coder
# Cross-session "agentic memory" is ON by default and may live outside the container,
# so turn it off. The rest pre-answers first-run screens and pins behaviour.
RUN copilot config memory false \
 && copilot config autoUpdate false \
 && copilot config banner never \
 && copilot config showTipsOnStartup false
# Copilot's 2 built-in skills are turned off (verified with `copilot skill list`), so the only skill an
# agent can see is the experiment skill.
RUN copilot skill disable customize-cloud-agent && copilot skill disable github-pr-media
# COPILOT_ALLOW_ALL=true (exactly "true") also trusts the working folder, which is what
# loads its .github/skills.
ENV COPILOT_AUTO_UPDATE=false \
    COPILOT_ALLOW_ALL=true
# Model: Kimi K3 (Moonshot), a third provider. It only accepts none/low/high/max effort
# (no medium; verified with 1.0.92), so it runs at high, its own default.
CMD ["copilot", "--allow-all", "--model", "kimi-k3", "--reasoning-effort", "high"]
