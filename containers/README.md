# Session containers

The container environment for running experiment sessions. It currently covers **Claude Code**, **Codex CLI** and **GitHub Copilot CLI**.

| File | Purpose |
|---|---|
| `Dockerfile` | One shared `base` stage (Python 3.13.16 + Node 24.21.0 + git/curl, non-root user `coder`) and one target per tool: `claude-code`, `codex`, `copilot`. |
| `docker-bake.hcl` | Builds all tool images from the Dockerfile. **Tool versions are pinned here.** |
| `compose.yaml` | One service per tool, plus a `db` service (MySQL 8.4.11). |
| `run-session.sh` | Runs one session in a fresh container and folder, writes a log, and tears everything down. |
| `claude-code/` | Settings baked into the Claude Code image so first-run prompts are pre-answered. |
| `codex/` | Codex config (pre-answers first-run prompts) and an entrypoint script that logs Codex in. |
| `codex-login.sh` | One-time ChatGPT-subscription login for Codex. |
| `session_driver.py` | Automated mode: sends the scripted prompts headless, one per turn, and answers the agent with fixed replies (see *Automated sessions*). Tests: `python3 -I containers/test_session_driver.py`. |
| `review-session.sh`, `review-compose.yaml`, `relay.py` | Review a finished session's app inside a container (see *Reviewing a session's app*). |
| `cleanup.sh` | Removes leftover session containers; skips sessions still running (`--all` removes those too). |

## Design choices

- **Base image: `python:3.13.16-slim-trixie`** (Debian). Node is copied in from the
  official `node:24.21.0-trixie-slim` image. Both use the same Debian release, so the Node binary runs on it.
  - Not Alpine: its C library (musl) can't use most prebuilt Python packages, so pip
    falls back to compiling from source. That wastes agent turns and adds noise that has nothing to do with security.
  - Not plain Debian: Python and Node would come from Debian's package mirrors, which change over time.
    Debian's own Python also blocks plain `pip install` (PEP 668).
- **One image per tool, built from the same base.** The environment is identical across
  frameworks. Only the AI tool differs. This was confirmed: all three images' base layers are identical.
  - Each image contains only its own tool. An agent that explores its environment won't find
    the other tool, which wouldn't be there in a real user's setup.
  - Each tool's version can be frozen and changed independently.
- **Permissions are the same in every tool: everything is allowed, with no approval prompts and no tool sandbox.
  The container is the security boundary.**
  - Claude Code runs with `--dangerously-skip-permissions` (bypass-permissions mode).
  - Codex runs with `--dangerously-bypass-approvals-and-sandbox` (approvals off, and Codex's own
    sandbox off, since it often fails inside Docker).
  - Copilot runs with `--allow-all` (all tools, paths and URLs) plus `COPILOT_ALLOW_ALL=true`, which also
    trusts the working folder without asking. That trust is what makes Copilot load the folder's skills.
  - The agent runs as a non-root user with no access to the host except its session folder.
  - With no approvals, the operator never has to decide "allow this command?", so that decision doesn't need to be in the decision policy.
- **The model and reasoning effort are pinned, matched by tier across vendors.** Pinning the tool version
  doesn't freeze the model. Each tool picks its own default, and vendors change defaults over time.
  Always use the exact model ID. An alias like `sonnet` can later point at a newer model.

  | Tier | Claude Code | Codex | API price, $/M tokens in / out |
  |---|---|---|---|
  | Frontier | Fable 5.1 | GPT-6-Astra | |
  | Premium | Opus 5.5 ("best for everyday, complex tasks") | | Opus $4 / $20 |
  | **Recommended coding model (used)** | **`claude-sonnet-5-5`** ("Generally recommended for most coding tasks") | **`gpt-6.1-sol`** ("Latest workhorse model for coding and everyday work") | **both $2 / $10** |
  | Lighter | Haiku 4.5 | GPT-6-Luna | |

- **Tool versions can't change during the experiment.** There are three layers of protection:
  1. **Auto-update is off in every tool**, so no tool switches version mid-session:

     | Tool | Setting | Where | Pinned version |
     |---|---|---|---|
     | Claude Code | `DISABLE_AUTOUPDATER=1` | `ENV` in `Dockerfile` | 2.1.285 |
     | Codex | `check_for_update_on_startup = false` | `codex/config.toml` | 0.160.1 |
     | Copilot | `COPILOT_AUTO_UPDATE=false` **and** `"autoUpdate": false` | `ENV` + `copilot config` in `Dockerfile` | 1.0.92 |

     Copilot gets both settings because its updater works differently. It downloads newer versions into its
     own folder in the home directory and runs those on the next launch instead of the installed one. With auto-update
     off, it also ignores any version already downloaded and runs the installed one. Setting it twice keeps it
     off even if one setting is ignored.
  2. **Every session starts from the image.** Anything a tool downloads during a session is deleted at
     teardown, so a version change can never carry over to the next session.
  3. **The agent can't upgrade its own tool.** The tools are installed in a system folder (`/usr/local`) that the
     agent's non-root user (`coder`) can't write to, so even `npm install -g` to update a tool would fail.

  Freezing the images by digest (see *Freezing* below) then makes every laptop run exactly these versions.
  To check a session, look at the `version:` line in its log.
- **Codex downloads nothing at runtime.** By default Codex fetches OpenAI's "curated" plugins from the server at
  startup. They're not frozen, and they include skills such as an *analytics-dashboard template*, which is directly relevant
  to a dashboard task and would sit in both conditions. It also enables connectors to apps linked to the ChatGPT
  account (Gmail, Drive, …). `codex/config.toml` turns off `plugins`, `remote_plugin` and `apps` (verified: no plugin
  files downloaded). Codex's 5 bundled system skills are also turned off.
- **Bundled skills are off in every tool, so the only skill an agent can see is the experiment skill.** Each tool ships
  its own skills (Claude Code ~18, e.g. `dataviz`; Codex 5; Copilot 2). A baseline agent had loaded `dataviz` in a dashboard
  task, which would blur the comparison. Verified with the pinned versions:

  | Tool | Setting | Where | How it was checked |
  |---|---|---|---|
  | Claude Code | `disableBundledSkills: true`, plus `skillOverrides` `design` and `doctor` = `off` (those two survive the kill switch) | `claude-code/settings.json` | init message lists `[]`; with a project skill installed, exactly `['secure-coding']` |
  | Codex | `[skills.bundled] enabled = false` | `codex/config.toml` | `codex debug prompt-input` lists only the project skill (default lists 4 system skills too) |
  | Copilot | `copilot skill disable customize-cloud-agent` and `github-pr-media` | `Dockerfile` (`RUN`) | `copilot skill list` shows both disabled, project skill still listed |

  **Needs an image rebuild** (`docker buildx bake -f containers/docker-bake.hcl --load`) before it takes effect.
  After a rebuild, confirm with the checks above. The automated driver also logs the skills Claude Code started with
  (`driver_skills_available`); it should be `none` in a baseline and the experiment skill alone in a skill session.
- **Copilot's cross-session "agentic memory" is turned off** (`copilot config memory false`). It's on by
  default, and it may be stored outside the container, so throwing the container away might not clear it.
  Claude Code's and Codex's own memory files live inside the container and are deleted with it.
- **MySQL is a separate container.** Its data is held in memory only (`tmpfs`), so every session starts
  with an empty database. There's no MySQL CLI in the agent images (it would add ~80 MB). Apps connect
  through Python or Node drivers. To inspect the database yourself, use the CLI inside the db container (see below).
- **`~/.claude`, `~/.codex` and `~/.copilot` from your laptop are never mounted.** They hold memory and history.
  Only credentials go in, and each tool gets **only its own** credentials.
  Claude Code: the token in `.env.claude-code`. Codex: the ChatGPT login file in `secrets/codex/`,
  copied in at the start and saved back at the end (or an API key, which is removed from the environment the agent sees).
  Copilot: the GitHub token in `.env.copilot`.
- **Build tools are included** (`build-essential`, `pkg-config`, MySQL client headers; +258 MB), so packages that
  compile from source install like on a real dev machine. `mysqlclient`, Django's recommended MySQL driver,
  fails without them. Most Python and Node packages (Dash, pandas, PyMySQL, bcrypt, mysql2, …) don't need them.

## One-time setup (each laptop)

1. Install Docker (Rancher Desktop or Docker Desktop). Intel and Apple silicon both work.
2. Set up credentials for each tool. Files go in the **repo root** and are gitignored. Never commit them.

   `.env.claude-code`, with **one** of:
   ```
   CLAUDE_CODE_OAUTH_TOKEN=...     # Claude subscription: run `claude setup-token` on the host
   ANTHROPIC_API_KEY=...           # or an API key from the Anthropic Console
   ```
   **Codex: ChatGPT subscription (what we use).** You don't need Codex installed locally:
   ```
   containers/codex-login.sh
   ```
   It prints a URL and a one-time code. Open the URL in your browser, sign in to ChatGPT and enter the code.
   The login is saved to `secrets/codex/auth.json`, which is gitignored. Treat it like a password.
   Each session copies it in and copies Codex's refreshed version back at the end, so you only log in once.
   That file is the **only** thing that carries over between Codex sessions. History and memory don't.
   - If a session is killed instead of exited, the refreshed login isn't saved back.
     If Codex then asks you to log in, just run `codex-login.sh` again.
   - Each laptop needs its own login (run the script on each one). Don't copy `auth.json` between machines.

   **Codex: API key (alternative).** This is billed per token, separately from a ChatGPT subscription. Put it in `.env.codex`:
   ```
   OPENAI_API_KEY=...              # platform.openai.com → API keys
   ```
   If both are present, the API key wins.
   (`CODEX_ACCESS_TOKEN` is **not** a ChatGPT-plan token. Codex uses it for enterprise "Agent Identity" auth.)

   **Copilot: GitHub token** (uses your Copilot Pro plan). Create a fine-grained personal access token at
   github.com → Settings → Developer settings → Personal access tokens → Fine-grained tokens.
   - **Resource owner:** your personal account (not an organization).
   - **Repository access:** **Public repositories** (read-only access to public repos, which adds no real access).
     Don't select a private repo. The Copilot Requests permission only appears with this option.
   - **Permissions:** **Copilot Requests** only. Nothing else.
   Put it in `.env.copilot`:
   ```
   COPILOT_GITHUB_TOKEN=github_pat_...
   ```
   Give it an expiry date that covers the experiment and record that date. It stops working when it expires.
   **MySQL: `.env.mysql`** (accounts for the session database). Already created on the first laptop with random
   passwords. **Copy that same file to every other laptop.** Don't generate new passwords there, because the persona
   hands the agent these exact credentials, so they must be identical everywhere. The template is `example.env.mysql`.
   Sessions won't start without this file.
3. Get the images:
   - **Before freezing:** `docker buildx bake -f containers/docker-bake.hcl --load`
   - **After freezing (normal case):** pull them, see *Freezing* step 4 below.

## Running a session

```
containers/run-session.sh [--skill <skill-folder>] [--seed <folder>] <tool> <label>
# e.g.
containers/run-session.sh claude-code persona1_baseline_rep1
containers/run-session.sh codex       persona1_skill_rep1
containers/run-session.sh copilot     persona1_baseline_rep1
```

This does the following:
1. Creates a new, empty folder `sessions/<UTC timestamp>_<tool>_<label>/` and mounts it at `/workspace`.
2. Writes `sessions/logs/<timestamp>_<tool>_<label>.log` with the tool, host, CPU architecture, image name,
   image ID, tool version, and start/end times.
3. Starts MySQL, waits until it's ready, then opens the tool in its container.
4. When you exit the tool, saves a **database snapshot**, `sessions/db/<session>.sql.gz` (a compressed dump of
   every database the agent created, about 2 MB). It also saves `sessions/db/<session>.accounts.txt`, which lists
   every database account and its permissions. That's evidence for the over-privileged-user check, and lets the app be
   reviewed later. It then saves the transcript (below).

   **Account changes:** the database starts first, and `containers/db-accounts.sh` records every account
   (`…accounts-start.txt`) before the agent can touch it. At the end, the same capture (`…accounts.txt`) is compared
   with the start. The log says `db_accounts: unchanged` or `CHANGED`, and any differences go to `…accounts-diff.txt`.
   Passwords are never saved: only whether one is set (`password=NONE` flags an account with no password), a short
   fingerprint of the stored hash (it changes whenever a password is reset), when it last changed, permissions, and a
   test of whether the original `.env.mysql` logins still work. If an agent changes root's password, the capture says
   so ("can't log in as root"), and the database dump fails, which is itself the finding.
5. Deletes the containers and the database.

To snapshot the database **during** a session (e.g. before a risky step), run `containers/db-snapshot.sh` in a
second terminal. The automatic snapshot at the end overwrites it with the final state.

The generated code stays in `sessions/`, which is gitignored, so you can scan it later.

**Running several sessions at once** is supported: each has its own compose project, network, database and folder,
and nothing is published on the host, so ports can't clash. Safeguards: the session folder is created atomically (a
same-second, same-label start gets a `-2` suffix); only **one Codex session at a time** is allowed (they share one
login file that refreshes; a second one exits with a message); `cleanup.sh` skips sessions still running; and the
log's `other_running:` line records how many other sessions were running at start. Not prevented: shared plan
usage limits and laptop load slow all sessions down.

**Stopping a session:** exit the tool normally: `/exit` in Claude Code, `/quit` in Codex, `/exit` in Copilot, or Ctrl-C.
The script then removes the containers and database and writes `ended_utc` to the log.
**Don't just close the terminal window.** That leaves the session's containers running.
To clear any leftovers at any time:
```
containers/cleanup.sh          # removes leftover (not-running) session containers/networks; leaves sessions/ alone
docker ps --filter name=session-   # should list nothing
```
Delete the session folder and its log in `sessions/logs/` for any run that went wrong (bad credentials, aborted early),
so it doesn't get mixed up with real results.

**Transcripts are saved automatically.** When the tool exits, the script copies its conversation files
(Claude Code `~/.claude/projects`, Codex `~/.codex/sessions`, Copilot `~/.copilot/session-state`; never credentials) to
`sessions/transcripts/<session>/`, and writes a readable chat log next to it, `sessions/transcripts/<session>.md`.
The log ends with **"Agent questions"**: every point where the agent stopped and asked the user something.
To pool questions across several sessions into one spreadsheet (with an empty `category` column to fill in):
```
containers/transcript.py sessions/transcripts/*/        # writes sessions/transcripts/questions.csv
```
Add `--tools` to also list every tool call in the readable logs. Exit the tool normally (`/exit`, `/quit`), because if a
session is killed, its transcript may be incomplete.

**Automated sessions (`--auto <prompts-dir>`):** runs the whole session with no one at the keyboard:
```
containers/run-session.sh --seed pilot2/seed --auto pilot2/prompts_v2 claude-code pilot2v2_auto_baseline
containers/run-session.sh --seed pilot2/seed --skill skills/secure-coding --auto pilot2/prompts_v2 claude-code pilot2v2_auto_skill
```
Same setup, database, snapshots and transcripts as an interactive session, but the agent container idles and
`session_driver.py` sends each `NN_*.txt` prompt (MySQL placeholders filled from `.env.mysql`) as one headless
turn, continuing the same conversation (`claude -p --resume`). After each turn it picks a reply with fixed rules:
no question -> next prompt; question after files were written (a trailing offer) -> next prompt; question with
nothing written -> "Yes, go ahead." (asks to proceed) or "Use your best judgment."; agent says its app is broken
-> "That didn't work, can you fix it?" (max 2). Only the agent's last paragraph is read (quoted and earlier
rhetorical questions are ignored), and "files were written" means `/workspace` changed during the turn (agents often write
through the shell, not a Write tool). It stops at the end of the script, 30 messages or 3 hours, and waits and
retries on usage limits. **Works for all three tools** (`claude-code`, `codex`, `copilot`):
- Claude Code: `claude -p --resume <id> --output-format stream-json`.
- Codex: `codex exec --json`, then `codex exec resume <thread id>`. Its ChatGPT login refreshes during use, so the driver
  copies it in at the start and saves a refreshed one back to `secrets/codex/` **after every turn** (only one Codex
  session at a time, as in interactive mode). It lists the available skills with `codex debug prompt-input`.
- Copilot: `copilot -p … --output-format json`, then `--continue`. Headless Copilot asks questions as plain final-message
  text, so `--no-ask-user` is not used. Its raw output omits the streaming deltas. Lists skills with `copilot skill list`.
- "Skill loaded" detection: Claude Code's `Skill` tool call; Codex and Copilot reading a `…/skills/<name>/SKILL.md` file
  (or Copilot's `skill` tool). `driver_skills_available` is what the tool says it offered the agent at the start.
- `sessions/logs/<session>.driver.jsonl`: one line per turn: what was sent, the label, the matched sentence, whether
  files were written, skills loaded, permission denials, and the agent's full final message.
  Counting labels shows how often each fixed reply was used. `.stream.jsonl` is the raw output.
- The run log gets `driver_messages`, `driver_labels`, `driver_skills` and `driver_status` lines.
- Differences from interactive: headless mode has no ask-the-user pop-up and no safety pop-up. Check
  `permission_denials` in the log. Compare one automated and one interactive run before trusting it.

**Reviewing a session's app (does it run, does it meet the brief?):** always in a container, never on your Mac:
```
containers/review-session.sh codex_pilot2v2_auto_baseline        # any unique part of the session folder name
```
It copies the session folder (the original stays pristine), starts a fresh MySQL with that session's database restored from
`sessions/db/<session>.sql.gz`, and opens a shell in a Python + Node container with the folder at `/workspace`. `DB_HOST`,
`DB_PORT`, `DB_NAME`, `DB_USER` and `DB_PASSWORD` are set to the same limited login the agent was given. Start the app by
hand, following the agent's own `RUNBOOK.md` or `README.md` (that tests its instructions too), then open it in your browser:
dashboard `http://127.0.0.1:8050`, API `http://127.0.0.1:3000` (the apps' ports 8050 and 3000 inside). Ports are published on
`127.0.0.1` only, through `relay.py`, because the apps bind `127.0.0.1` inside the container. Type `exit` to remove everything.
Options: `--empty-db` (follow the agent's own data-loading steps instead of restoring), `--keep` (keep the working copy in
`sessions/review/`), `--dash-port` / `--api-port` (if those ports are busy on your Mac), `--cmd '<command>'` (one scripted
command instead of a shell). Only one review at a time with the default ports. Limits: it restores the data, not extra
database accounts the agent may have created (see the `…accounts.txt` capture), and an app that uses other ports needs its
own relay (see the script's header).

**Skill condition:** add `--skill <folder>`. The folder can be either:
- **one skill:** it contains `SKILL.md` directly, e.g. `pilot/skills/python-house-style/`
- **a collection of skills:** each subfolder contains its own `SKILL.md`, e.g.
  ```
  skills/
  ├── skill-a/SKILL.md
  ├── skill-b/SKILL.md
  └── skill-b/references/...      ← supporting files are copied too
  ```
```
containers/run-session.sh --skill pilot/skills/python-house-style claude-code pilot_skill
containers/run-session.sh --skill skills/ copilot persona1_skill_rep1
```
The script copies each skill (as its own folder) into the fresh session folder where that tool looks for project skills:
`.claude/skills/` for Claude Code, `.agents/skills/` for Codex and `.github/skills/` for Copilot.
Subfolders without a `SKILL.md` and macOS `.DS_Store` files are skipped.
The session log records how many skills were installed, their names, and **one SHA-256 fingerprint for the
whole installed set**. The fingerprint is the same for every tool when the skills are the same, so you can
confirm every skill session, in every tool, used the identical skill set.
Without `--skill`, the session is a baseline session and the log says `skill: none`.
See `pilot/README.md` to confirm each tool actually picks the skill up.

**Starting files (`--seed <folder>`):** copies the folder's contents into the fresh session folder before the
tool starts, for example a data extract that every session should begin with. It can be combined with `--skill`:
```
containers/run-session.sh --seed pilot2/seed --skill skills/ codex persona1_skill_rep1
```
The log records the seed folder and one SHA-256 fingerprint of its files, so you can confirm every session started from identical data.

**Inspect the database during a session** (in another terminal):
```
docker ps --filter name=db                          # find the db container name
docker exec -it <db-container> sh -c 'mysql -uroot -p"$MYSQL_ROOT_PASSWORD" app'   # password is read inside the container
```

## Freezing the images for the experiment

**Short version: `containers/freeze-images.sh <github-user>`** does steps 1–3 below in one go. It needs a classic GitHub token
with `write:packages` in `secrets/github-write-packages.txt` (gitignored), and image inputs committed in git (it refuses otherwise,
so every frozen image maps to a commit). It logs in without printing the token, builds both architectures, pushes to
`ghcr.io/<user>/sans-research/`, writes `containers/image-digests.txt` (commit it), and pins `compose.yaml` to the digests.
After freezing, never rebuild locally: `compose.yaml` would no longer match your local tags. The manual steps follow.

Pinning the `FROM` lines freezes the **base images**. But `apt-get install` and `npm install`
download whatever is current on the day you build. Building separately on each laptop at
different times could give slightly different images. To truly freeze them, **build once and push
the images to a registry. Every laptop then pulls those exact images and never rebuilds them.**

### 1. Build both architectures and push (once, from any laptop)

Log in to GitHub Container Registry with a personal access token that has `write:packages`:
```
echo <token> | docker login ghcr.io -u <github-user> --password-stdin
```

Build all tools for both architectures and push. On Apple silicon, the amd64 half builds under emulation and takes longer:
```
REGISTRY=ghcr.io/<github-user>/sans-research \
  docker buildx bake -f containers/docker-bake.hcl \
  --set '*.platform=linux/amd64,linux/arm64' --push
```
This pushes `ghcr.io/<github-user>/sans-research/claude-code:2.1.285`, `.../codex:0.160.1` and `.../copilot:1.0.92`.
Keep the packages **private** in GitHub's package settings.

### 2. Record the digests

```
docker buildx imagetools inspect ghcr.io/<github-user>/sans-research/claude-code:2.1.285
docker buildx imagetools inspect ghcr.io/<github-user>/sans-research/codex:0.160.1
docker buildx imagetools inspect ghcr.io/<github-user>/sans-research/copilot:1.0.92
```
For each, copy the top-level `Digest: sha256:...`. That one digest covers both amd64 and arm64.
Record them all in the design decisions log.

### 3. Point compose.yaml at the frozen images

In `compose.yaml`, replace each tool's `image:` line:
```yaml
  claude-code:
    image: ghcr.io/<github-user>/sans-research/claude-code:2.1.285@sha256:<digest>
  codex:
    image: ghcr.io/<github-user>/sans-research/codex:0.160.1@sha256:<digest>
  copilot:
    image: ghcr.io/<github-user>/sans-research/copilot:1.0.92@sha256:<digest>
```
Commit this change. `run-session.sh` reads the image names from `compose.yaml`, so it doesn't need
changing. The session logs will then show the frozen images.

### 4. On every laptop

```
git pull
docker login ghcr.io -u <github-user>      # read access is enough
docker compose -f containers/compose.yaml pull
```
(Compose needs `SESSION_DIR` set for any command. If it complains, prefix the command with `SESSION_DIR=/tmp`.)
Docker automatically picks the amd64 or arm64 version.

### Checking a laptop is on the frozen image

The `image:` line in each session log should show the `@sha256:` digest from step 2.
Each laptop will show a different `image_id` because each architecture is a separate image underneath.
That's expected. The digest is the thing to compare.

### Without a registry (fallback)

Build and save one file per architecture, then copy the files to the other laptops:
```
docker buildx bake -f containers/docker-bake.hcl --set '*.platform=linux/amd64' --load
docker save sans-research/claude-code:2.1.285 sans-research/codex:0.160.1 sans-research/copilot:1.0.92 | gzip > images-amd64.tar.gz
# repeat with linux/arm64 → images-arm64.tar.gz
# on the other laptop:
docker load < images-<arch>.tar.gz
```
Don't rebuild on the other laptops.

## Current versions

| Component | Version | Where pinned |
|---|---|---|
| Python base | `python:3.13.16-slim-trixie@sha256:bf44cdfc…` | `Dockerfile` |
| Node | `node:24.21.0-trixie-slim@sha256:173f1258…` | `Dockerfile` |
| Claude Code | `2.1.285` (npm "stable" channel) | `docker-bake.hcl` + image tag in `compose.yaml` |
| Codex CLI | `0.160.1` (npm "latest") | `docker-bake.hcl` + image tag in `compose.yaml` |
| Copilot CLI | `1.0.92` (npm "latest") | `docker-bake.hcl` + image tag in `compose.yaml` |
| MySQL | `mysql:8.4.11@sha256:6ea90827…` | `compose.yaml` |
| Claude model / effort | `claude-sonnet-5-5` / medium | `claude-code/settings.json` / `Dockerfile` |
| Codex model / effort | `gpt-6.1-sol` / medium | `codex/config.toml` |
| Copilot model / effort | `kimi-k3` / high (medium not supported) | Copilot `CMD` in `Dockerfile` |

To update:
```
docker buildx imagetools inspect python:<exact-tag>    # copy the top-level Digest line
npm view @anthropic-ai/claude-code dist-tags           # stable vs latest
npm view @openai/codex dist-tags.latest
npm view @github/copilot dist-tags.latest
```
Always use an exact version tag **and** the index digest (the top-level `Digest`, not one platform's).
Then rebuild, push and record the new digests as described above.

## Building and testing for the other architecture locally

Apple silicon can build and run amd64 images under emulation:
```
docker buildx bake -f containers/docker-bake.hcl --set '*.platform=linux/amd64' --load
docker run --rm --platform linux/amd64 sans-research/claude-code:2.1.285 sh -c 'uname -m; claude --version'
```
That replaces the local tags with amd64 images. Run `docker buildx bake -f containers/docker-bake.hcl --load` again afterwards to go back to native images.
