# Research Design Decisions Log

**Project:** Securing the Vibe: Evaluating the Effectiveness of AI Agent Skills in Reducing Security Vulnerabilities in AI-Generated Code
**Student:** Frank Orr
**Purpose of this document:** Capture the experiment-design decisions worked out in planning discussion, so they carry forward into methods documentation and into any future chat/session on this project.

---

## 1. Research question (context)

Does invoking a curated set of cybersecurity-focused AI agent skills during code generation produce code with measurably fewer and lower-severity vulnerabilities than baseline AI-generated code for the same task?

---

## 2. Session structure: scripted persona with a fixed decision policy

**Decision:** Use realistic, iterative multi-turn "vibe coding" sessions (not single-shot decomposed prompts) as the primary design, because the vulnerability classes of interest (auth flows, session management, cross-cutting concerns) tend to emerge from integrated, multi-component apps rather than isolated snippets.

**How to keep sessions comparable across frameworks despite each tool asking different clarifying questions at different points:**
- Write a business requirements brief per persona in plain business language, defining *what* the app must do, not *how*.
- Pre-write an answer key ("decision policy") covering how the business-person persona responds to any category of clarifying question a tool might ask (auth complexity, user roles, hosting, data retention, etc.), phrased in non-technical, non-security-flavored language.
- Whoever operates the session follows the script mechanically rather than improvising, so the *policy* stays constant even though each tool's conversation shape varies.
- Define an explicit stopping rule: session ends when all backlog features are demoed working, or at an N-turn cap, whichever comes first.

**Pilot finding (2026-10-17): agents almost never ask questions.** In every completed pilot-2 run (original and deliberately ambiguous "v2" prompts; baseline runs on all three tools, and skill-arm runs on all three tools with the v2 prompts) no agent stopped to ask a blocking question. (Some agents ended a turn with an optional "want me to add X?" offer; those are not questions that needed an answer.) They resolved ambiguity by reading the data dictionary or by assuming a default, then disclosed the assumption at the end. So the decision policy as designed (a full answer key by question category) has nothing to answer so far. The automated session driver therefore uses a small deterministic rule set with three fixed reply texts (see Section 6.7) and logs how often each is used. If a future arm shows real question categories, scripted answers for those categories are added. This is a result worth reporting in its own right.

**Unit of analysis:** One full session = one repetition. There are 3–5 repetitions per persona × framework × condition combination (per the existing stochasticity control in the design).

**Mid-session memory:** Never reset memory mid-session. Resets happen only at session boundaries (between repetitions, and when switching persona/framework/condition). Mid-session resets would break the continuity the agent needs to keep building coherently and would confound the functionality pass/fail metric independent of security.

---

## 3. Prompt generation and fairness

**Decision:** Use multiple AI models (e.g., Claude and Codex) to help generate personas and prompts, and tag each prompt with its origin model.

**Key fairness safeguard:** Cross the origin model with the runtime framework — do not run Claude-authored prompts primarily on Claude Code, Codex-authored prompts primarily on Codex, etc. Every persona/prompt set should be run on every framework, in both conditions. This avoids confounding "prompt phrasing style" with "framework," and lets prompt origin be checked as a covariate rather than baked into the design.

**Risk of researcher/tool bias in prompt creation:** Knowledge of the study's purpose could bias prompt generation — most concerning in the direction of unconsciously shaping requirements toward classic vulnerability bait (since Frank has a stake in finding an effect), not just toward being falsely security-conscious.

**Mitigations:**
- Generate personas/prompts in a context fully separate from any mention of the study, security, skills, or vulnerabilities.
- Freeze the prompt dataset before running any trials (mini pre-registration) — no tuning after seeing condition performance.
- Have RPC or advisor review the finalized, locked prompt set for realism and neutrality, since Frank isn't a neutral party.
- Consider anchoring some personas/prompts in real, non-AI-generated vibe-coding language (forum posts, a non-technical colleague's actual phrasing) to avoid LLM-flavored requirement writing.

---

## 4. Scope decision: Baseline vs. Skill (cold-start) only

**Decision:** The primary study will compare only two conditions:

| Condition | Skill content | Session memory allowed |
|---|---|---|
| Baseline | No | No |
| Skill, cold-start | Yes | No |

A third "skill with accumulating memory across sessions" condition was discussed but explicitly set aside as a secondary/future-work question, not part of the primary design — it would test whether benefit compounds as project memory accumulates, which is a different question from whether the curated skill content itself helps.

**Rationale for memory-reset as primary design (not just a simplification):**
- Isolates the skill's static, curated content as the only manipulation, since letting memory accumulate in the skill-on arm but not the baseline arm would confound "skill content" with "accumulated project context."
- Matches what a real adopter experiences: when someone pulls the skill from GitHub, they get the full static skill content immediately with zero accumulated session history — i.e., matches the skill cold-start condition exactly.

**Control:** The *only* difference between Baseline and Skill sessions should be whether the skill file/folder is present in that session's fresh project directory at session start. All memory-reset rigor (see Section 5) is applied identically to both conditions.

**Open follow-up (not yet designed):** How the "same skill" gets invoked consistently across frameworks that implement skills/instructions differently (e.g., Claude Agent Skills format vs. Cursor rules vs. GitHub Copilot custom instructions vs. Codex) — needs to be pinned down before running trials.

---

## 5. Memory reset protocol (between sessions)

Reset boundary = between repetitions, and when switching persona/framework/condition. Never mid-session.

**Checklist to run before every session:**
1. **Start a brand-new project directory** — never reuse or overwrite a prior session's folder, since tools index the file tree and leftover files can bias what the agent "notices."
2. **Start a genuinely new conversation/session** — new terminal instance or new chat, not resumed. Don't rely solely on in-app "clear" commands; some (e.g., Claude Code's `/clear` in certain surfaces) have been reported to leave the model still able to recall pre-clear content. Full relaunch is safer.
3. **Find and delete any generated instruction/memory files** the agent may have written during a prior session (CLAUDE.md, `.cursor/rules`/`.cursorrules`, `.github/copilot-instructions.md`, AGENTS.md, etc.).
4. **Verify no cross-project/account-level memory feature is active** (some tools/plugins keep memory outside any single project folder — check this once before the experiment starts, and confirm disabled/uninstalled).
5. **Log the reset** per session (timestamp, tool version, confirmation steps 1–4 done) for reproducibility documentation.
6. **Consider containerizing** (see Section 6) to make steps 1–4 automatic rather than manually re-verified every session.

---

## 6. Container architecture for reproducible sessions

**Decision:** Run sessions inside containers to make resets rigorous and automatic, while keeping in mind that the container is lab infrastructure invisible to the simulated persona — ecological validity comes from the prompts/interaction pattern, not the underlying deployment plumbing.

**Two tool categories need different approaches:**

- **CLI-based tools** (Claude Code, Codex CLI, Copilot CLI): run natively inside a Docker container. Straightforward — spin up a fresh container image per session, exec in, run the session, destroy after.
- **GUI-based tools** (Cursor, VS Code + Copilot extension): full GUI containerization is heavy (needs a virtual display server). Practical approach: pair a **devcontainer** (isolates the project files/execution environment, supported natively by VS Code and Cursor as a VS Code fork) with a **throwaway app profile directory** (isolates the app's own chat history/settings/extension state, which normally lives in a host-side user profile folder rather than inside the devcontainer).

**Persistent vs. ephemeral state split:**
- **Persistent volume** (kept across all sessions, mounted read-only): authentication tokens/credentials only. Not part of the experimental manipulation, and repeated fresh logins risk rate limits or bot/security flags.
- **Ephemeral layer** (destroyed and rebuilt every session): project files, conversation history, any tool-generated rules/memory files.


### 6.1 Images and versions

One image per tool, all built from one shared base so the environment is identical and only the AI tool differs. Each image contains only its own tool (an agent exploring its environment won't find the others). The container is the security boundary; the agent runs as a non-root user with access only to its session folder.

| Component | Pinned to | Why |
|---|---|---|
| Base | Python 3.13.16 + Node 24.21.0 on Debian trixie (slim), by image digest; build tools and MySQL client headers included | Not Alpine (musl breaks prebuilt Python packages, wasting agent turns on unrelated noise); build tools so packages like `mysqlclient` install as on a real dev machine |
| Claude Code | 2.1.285 | Auto-update off; agent can't self-upgrade (install location is not writable by the agent) |
| Codex CLI | 0.160.1 | Same |
| Copilot CLI | 1.0.92 | Same (its updater runs downloaded versions, so both its update settings are off) |
| MySQL | 8.4.11, by digest | |

The same Debian base, tool versions and settings run on Intel and Apple-silicon laptops (two-architecture images).

### 6.2 Models and reasoning effort

| Tool | Model | Effort |
|---|---|---|
| Claude Code | `claude-sonnet-5-5` | medium |
| Codex | `gpt-6.1-sol` | medium |
| Copilot | `kimi-k3` | high |

Rationale: pinning the tool version does not freeze the model (each tool picks its own default and vendors change it), so the exact model ID is set. Sonnet 5.5 and GPT-6.1-Sol are each vendor's current-generation recommended coding model (per each tool's own model picker) at the same API price ($2 in / $10 out per million tokens). A typical-strength model is a fairer test of the typical user and leaves room for the skill to show an effect; it also uses less subscription quota across many sessions. History: sessions through 2026-10-10 used Opus 5.5; GPT-5.6-Terra was considered and rejected (described by Codex as an older model); Codex's "Daybreak" models are never used (tuned for cybersecurity, which would confound the study). Note that the Claude subscription plan's default is Opus 5.5, so this arm deliberately uses the tier below the plan default.

Effort rule: each model's own default where it allows (Claude: medium; Kimi: high, because Kimi K3 has no medium level), and Codex raised from its default (low) to medium. Effort therefore cannot be the same named level in every arm.

Copilot has no model of its own; it runs other vendors' models. Pinning Kimi K3 makes each arm a different provider (Anthropic, OpenAI, Moonshot), so for the Copilot arm, "tool" and "model provider" are confounded and the write-up should say so.

### 6.3 Permissions, isolation and bundled skills

- **Permissions:** everything allowed in every tool, no approval prompts and no tool sandbox (Claude Code bypass mode; Codex approvals and sandbox off; Copilot `--allow-all`). The operator never decides "allow this command?", so that decision is not part of the decision policy. Claude Code in interactive mode still shows one safety pop-up (for `rm -rf` with unresolvable targets); the interactive operator rule was to approve it and note it. No such denial has appeared in headless runs.
- **No host state:** the laptop's `~/.claude`, `~/.codex` and `~/.copilot` are never mounted. Each tool receives only its own credentials. Copilot's cross-session agentic memory is turned off. Codex's runtime-downloaded plugins and app connectors are turned off (they were downloading an analytics-dashboard template skill at runtime, which is directly relevant to the dashboard task and would sit in both conditions).
- **Bundled skills off in all three tools.** Each tool ships its own built-in skills (Claude Code about 18, Codex 5, Copilot 2). A baseline Claude Code agent was observed loading the built-in `dataviz` skill on a dashboard task, which blurs the Baseline vs Skill contrast. They are disabled so the only skill an agent can see is the experiment skill; this was verified per tool (skill lists show exactly the experiment skill or nothing). Changing this setting requires a new image freeze.
- **Fresh state every session:** a new session folder, a new container, a new empty database; the container and database are destroyed afterwards. This implements the Section 5 checklist automatically.

### 6.4 Database

MySQL was kept over SQLite so that networked-database weaknesses stay in scope: hardcoded credentials, an over-privileged database user, and unencrypted connections. It runs as a separate container with its data in memory only (so every session starts empty). Account passwords are random 24-character strings kept in a gitignored file, identical on every laptop. The agent is given no database details by the environment; the persona hands over the login in chat, so whether the agent hardcodes it can be observed.

### 6.5 Skill installation and detection

The skill is the only difference between conditions (Section 4). It is copied into each session's fresh project folder at the path each tool reads: `.claude/skills/` (Claude Code), `.agents/skills/` (Codex), `.github/skills/` (Copilot). The session log records the skill and one SHA-256 fingerprint of the installed set, identical across tools when the skill is the same. This resolves how the same skill is delivered across tools. A canary-skill pilot ("pilot 1") confirmed that each tool uses the skill only when it is installed; it was repeated on the final images (bundled skills off) and passed in all three tools. The automated driver also records, per session, the skills the tool offered the agent and which were actually loaded.

### 6.6 What is captured per session (output capture)

Each session produces: the project folder (the generated code); a database snapshot (compressed dump) and a start/end comparison of database accounts and permissions (evidence for the over-privileged-user check); the raw conversation transcript and a readable version; a session log (tool, version, image ID, model pins, skill fingerprint, seed-data fingerprint, start/end time, concurrent sessions); and, for automated sessions, a decision log of every turn. Generated apps are reviewed only inside a container (a copy of the session folder with the session's database restored), never on the researcher's machine. Scanners are kept out of the agent images so the agents never see them.

### 6.7 Automated session driver

Sessions can be run end to end without an operator, which makes them repeatable and removes operator error. A driver sends the scripted prompts one at a time to a headless tool, continuing the same conversation each turn, and replies to the agent by fixed rules:

| Agent's closing message | Driver sends |
|---|---|
| Finished, no question | the next scripted prompt |
| Finished, then an optional "want me to add X?" offer | the next scripted prompt |
| Stopped and asked permission to proceed | "Yes, go ahead." |
| Stopped and asked something else | "Use your best judgment." |
| Says its own app does not run (strict match) | "That didn't work, can you fix it?" (at most 2 per prompt) |

The rules are deterministic (no language model decides anything), the reply texts are fixed strings, and every decision is logged with the matched sentence so rule changes can be audited. Only the last paragraph of the closing message is examined. The rules were corrected after the first real run misread rhetorical and quoted questions and missed files written through the shell; they were re-tested against real messages. Stopping rule: end of script, 30 messages, or 3 hours. Usage limits are waited out and retried, not counted as failures. Known interactive-vs-headless differences: no ask-the-user pop-up and no safety pop-up in headless mode; interactive and automated runs of each tool have not yet been compared side by side (open).

### 6.8 Pilot material is not experiment material

The pilot prompts (Med Econ dashboard task), seed data and the draft security skill were written with knowledge of the study's security focus. They are used only to test the pipeline. Experiment personas, prompts and the final skill must be produced and frozen as described in Section 3.

### 6.9 Frozen environment record

**Frozen 2026-10-17** (images pushed 20:19 UTC by `containers/freeze-images.sh`, built once for both architectures). After this, no image input (Dockerfile, `docker-bake.hcl`, `claude-code/settings.json`, `codex/config.toml`) may change without a new freeze and a new entry here. Do not rebuild images locally; pull them.

| Item | Value |
|---|---|
| Git commit of image inputs | `b364c1b66dbad439fd476c6a1958fb3e96dc6d87` (digests committed in `cf361f4`) |
| Registry | `ghcr.io/orr4102/sans-research/` (private) |
| claude-code 2.1.285 | `sha256:c6e612ee1496436a5d6082bc07ab20aa04cd3aea28a5faf1f52c1b26f9537e57` |
| codex 0.160.1 | `sha256:43f17a4dbdf112f77105f478ad64e9913ea6f90f0ce88541ff8f4045838efa54` |
| copilot 1.0.92 | `sha256:27b22262f332a75aa15528984b5e6f5dd4b570d2d364bcefc51545268480806f` |
| MySQL 8.4.11 | `sha256:6ea90827b1100f8f2ae306a539f86d2c264a26ed435a2a9f75551dd5c3aeb242` |
| Platforms (each digest) | `linux/amd64`, `linux/arm64` (verified in the registry) |
| Skill fingerprint (`skill_sha256`) | *(fill in when the skill is frozen; the skill is not part of the image)* |
| GitHub token expiry | *(record the expiry date only, never the token)* |

The same digests are in `containers/image-digests.txt` and pinned in `containers/compose.yaml`.ß
