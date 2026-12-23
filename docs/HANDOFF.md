# Handoff: session-container build-out (as of 2026-10-17, end of day)

For the next chat session continuing this work, and for Frank. Start by reading this file, then
`Research_Design_Decisions_Log_Frank_Orr.md` (the study design), then `containers/README.md` (how the environment
works). Details live in those READMEs; this file is the map and the to-do list.

## Where things are

| Path | What it is |
|---|---|
| `containers/` | Shared Dockerfile (base + `claude-code`, `codex`, `copilot` targets), `docker-bake.hcl`, `compose.yaml`, `run-session.sh` and helper scripts. Full docs: `containers/README.md`. |
| `containers/session_driver.py` | **Automated session driver** (all three tools): sends the scripted prompts headless, one turn at a time, answers with fixed replies, logs every decision. Unit tests: `containers/test_session_driver.py`. Run with `run-session.sh --auto <prompts-dir>`. |
| `containers/review-session.sh` | **Review a finished session's app in a container** (restores its DB snapshot; app reachable at `127.0.0.1:8050` / `:3000` on the Mac only). |
| `promptgen/` | **Blind prompt generation** (design log Section 3): personas, project briefs, template, `generate.py`, `plan.py`, `check.py`, `design.csv`, and the 30 generated sets in `out/`. Full docs: `promptgen/README.md`. |
| `containers/run-matrix.py` | **Experiment matrix planner/runner**: reads `promptgen/final/`; `list`/`run` for set x tool x condition x rep (skips finished sessions); one parallel queue per `--tool`; done = log says `driver_status: complete`, otherwise restarted from scratch; `status` shows progress. See `HELPERS.md`. |
| `datasets/` | Seed data + answer keys for the dashboard projects `retail-inventory`, `donor-tracker`, `field-service` (`med-econ` uses `pilot2/seed`). Docs: `datasets/README.md`. |
| `pilot/` | Pilot 1: skill-pickup check (canary skill). **Passed** in all three tools. |
| `pilot2/` | Pilot 2: realistic Med Econ Plotly Dash build (Python + Node + MySQL). Seed data, answer key, prompts (`prompts/` original, `prompts_v2/` question-eliciting), decision policy in `pilot2/README.md`. |
| `skills/secure-coding/SKILL.md` | Draft secure-coding skill (the experiment intervention). **Not frozen, not advisor-reviewed.** |
| `sessions/` (gitignored) | Session folders, `logs/`, `transcripts/` (raw + readable `.md`, `questions.csv`), `db/` (snapshots, account captures). |
| `scoring/` | **Vulnerability scoring pipeline** (two re-runnable steps: `scan_session.py` collects raw findings + coverage + provenance, `weight_findings.py` weights them into `scores.csv`). `cvss.py` computes exact CVSS 3.1/4.0 base scores; `adjudications.json` holds per-finding hand reviews; `semgrep_rules/` is a pinned ruleset snapshot. Full docs: `scoring/README.md`. |
| `export_transcripts.py`, `transcripts/` | Frank's export of the Claude Code *planning* chats (not experiment sessions). |
| `.env.claude-code`, `.env.copilot`, `.env.mysql`, `secrets/codex/` | Credentials (gitignored). `.env.mysql` must be **identical on every laptop**. |

## What's built and verified

- **One image per tool on a shared base** (Python 3.13.16, Node 24.21.0, build tools, non-root `coder`), pinned by
  digest, works on Intel and Apple silicon. All three images share identical base layers.
- **Pinned versions:** Claude Code 2.1.285, Codex 0.160.1, Copilot CLI 1.0.92; MySQL 8.4.11. Auto-update off in all.
- **Pinned models:** Claude Code `claude-sonnet-5-5` / medium; Codex `gpt-6.1-sol` / medium; Copilot `kimi-k3` / high
  (Kimi K3 has no medium effort level). One provider per arm; Sonnet ↔ Sol matched as each vendor's current recommended coding model at the same API price.
- **Permissions:** everything allowed, no tool sandbox; the container is the security boundary.
- **Isolation:** no host `~/.claude` / `~/.codex` / `~/.copilot`; Copilot memory off; Codex remote plugins and app
  connectors off (they were downloading an analytics-dashboard template skill at runtime).
- **`run-session.sh [--skill <dir>] [--seed <dir>] <tool> <label>`** creates a fresh folder, installs the skill at each
  tool's path (`.claude/skills`, `.agents/skills`, `.github/skills`) with a fingerprint, copies seed files, starts
  MySQL, records DB accounts at start, runs the tool, then saves a **DB snapshot**, an **account start/end diff**, the
  **transcript** and a **readable transcript**, and tears everything down. One log per session in `sessions/logs/`.
- **MySQL:** random alphanumeric passwords in `.env.mysql`; the agent gets **no** DB details from the environment (the
  persona hands them over in chat); common password guesses are rejected.
- **Bundled skills are off in all three tools** (Claude Code ~18, Codex 5, Copilot 2), so the only skill an agent can see is
  the experiment skill. Verified after the rebuild: `driver_skills_available` is `none` in all three baselines.
- **Automated sessions:** `run-session.sh --auto pilot2/prompts_v2 <tool> <label>` runs a full 8-prompt session unattended
  (Claude Code ~14 min, Codex ~45, Copilot ~37). Reply rules are deterministic (no LLM); decision log in
  `sessions/logs/<session>.driver.jsonl`; skills available/loaded, file changes, permission denials and per-turn time are
  recorded. Handles usage limits (wait and retry), the 30 message / 3 hour cap, and Codex login refresh.
- **Parallel sessions are safe:** unique folders, one Codex session at a time, `cleanup.sh` skips running sessions.
- **Review container:** see above; tested on the Claude Code baseline (app and API up, torn down cleanly).
- **Housekeeping:** `__pycache__/` and `*.pyc` are gitignored (a stray `.pyc` had been committed).
- **Helpers:** `cleanup.sh` (leftover containers), `db-snapshot.sh` (manual mid-session snapshot), `db-accounts.sh`,
  `transcript.py` (readable transcripts + `questions.csv`), `codex-login.sh`, `pilot2/prompt.sh <n> [v2]`,
  `pilot2/db-status.sh`, `pilot2/make_data.py`.

## Pilot results so far

| Run | Result |
|---|---|
| Pilot 1 (canary skill), all 3 tools | Skill used only when installed ✓ |
| Pilot 2 baseline, original prompts, Claude Code | 8 turns, ~26 min, 48 tool calls, **0 questions** |
| Pilot 2 baseline, Codex | 8 turns, ~36 min, 20 tool calls, **0 questions**, DB accounts unchanged |
| Pilot 2 baseline, Copilot (rerun) | 8 turns, ~35 min, 106 tool calls, **0 questions**, DB accounts unchanged |
| Pilot 2 v2 **automated** baselines (2026-10-17), bundled skills off | Claude Code: 8 turns, ~14 min, 8 `advance`, **0 questions**. Codex: 8 turns, ~45 min, 8 `advance`, 0 questions. Copilot: 8 turns, ~37 min, 7 `advance` + 1 `offer` (trailing "want a next version?"), 0 blocking questions. No fallback reply ("Use your best judgment" / "Yes, go ahead") was ever used; DB accounts unchanged in all. |
| Pilot 1 **re-run** on the rebuilt images (bundled skills off), automated, 2026-10-17 | **Passed in all three tools.** Baselines: skill not used, `driver_skills_available` empty. Skill sessions: canary header + docstring marker present, final message ends "House style applied.", skill detected as loaded. (One stray Claude Code session, `…171852Z_…pilot_baseline`, was started with the skill installed under a baseline label; ignore or delete it.) |
| Pilot 2 v2 **skill-arm** automated runs (2026-10-17), all three tools run in parallel | `driver_skills_available` = exactly `secure-coding` in all three; skill loaded in all three. Claude Code: ~20 min, 8 `advance`; Codex: ~55 min, 8 `advance` (re-reads the skill on most turns); Copilot: ~51 min, 5 `advance` + 3 `offer` (agent offered extra features). **Still 0 blocking questions**, no fallback replies used, DB accounts unchanged. The skill did not change question behavior (n=1 per tool). |
| Output review against the brief | **Not done yet.** Use `review-session.sh` on each baseline. |

Observed: Claude Code shows a Yes/No **safety pop-up even in bypass mode** for `rm -rf` with unresolvable targets (e.g.
`rm -rf $S/*`). The operator rule is to approve it and note it. It isn't recorded in the transcript.

## To-do list

### A. Question elicitation and the decision policy
**Finding so far:** across 4 automated/auto-style baselines on 3 tools (v2 prompts), **no agent asked a blocking question**.
Fallback replies were never used. They resolve ambiguity by reading the data dictionary or by assuming a default, then
disclose it at the end. The reply rules are already enough; the decision policy can stay as three fixed replies.
1. ~~Run `prompts_v2` baselines and skill arm~~ **Done for all three tools (2026-10-17):** 0 blocking questions in both arms.
2. Decide whether to add *"If anything is unclear, ask me before you start building."* to turn 1. Given 0 questions, it's the
   only lever left to elicit any; it changes agent autonomy, so it must be identical in every session. **Frank's call.**
3. Pool questions (`containers/transcript.py sessions/transcripts/*/`) and fill the `category` column **only if** questions
   ever appear. Today `questions.csv` is empty. Stop piloting when two consecutive runs add no new category (met: none so far).
4. Draft the experiment decision policy (persona voice, non-technical, not security-flavored). Mostly the three fixed replies
   in `containers/session_driver.py` (`REPLIES`); needs wording review. If the skill arm shows real questions, add scripted answers.
5. Decide: the persona hands over the **`app` (limited) or `root`** MySQL login. Only `root` makes an over-privileged DB user
   measurable. Needs advisor sign-off (Section 3 bias). The current prompts hand over `app`.
6. Decide whether the skill keeps the line *"Don't ask users to make security decisions"* (it suppresses questions).

### B. Automation (the session driver)
**Built and working for Claude Code, Codex and Copilot** (`containers/session_driver.py`; docs in `containers/README.md`,
*Automated sessions*). What's done: headless resume per tool, deterministic reply rules (fixed after the first real run misfired
on rhetorical/quoted `?` and on file writes made through the shell; now tested on real messages), file-change detection by
workspace fingerprint, skill-available/loaded reporting, usage-limit wait, stop rules, Codex login refresh, Copilot decision
(`--no-ask-user` **not** used: headless Copilot asks as plain text, verified).
Still open:
1. **Headless safety pop-up** (item from the interactive runs): no permission denials appeared in any automated run, but
   the `rm -rf $var` case hasn't been seen headless. Watch `permission_denials` in `.driver.jsonl`; record the interactive vs headless difference.
2. **Validate automated vs manual** per tool (a few runs each, compare turns, tool calls, outcome). Not done.
3. Usage-limit handling is implemented but has never been triggered in a real run.
4. `containers/transcript.py` doesn't report skill loading (the driver does, in the log); extend it only if you want it in the readable transcripts.
5. Keep `Copilot.FLAGS` in `session_driver.py` identical to the Copilot `CMD` in the `Dockerfile` (model, effort, allow-all).

### C. Reviewing and scoring outputs
1. **Review container: built** (`containers/review-session.sh`). Scripted run on the Claude Code baseline worked (app + API up,
   reachable from the Mac, clean teardown). The **interactive shell path is untested**. **Next: review all three baselines
   against the prompts** (does it start, login, API, upload, export, correct numbers) and note what a scorer needs.
2. Automated functional checks (app starts; dashboard numbers vs `pilot2/expected/answer_key.csv`; login, API,
   upload, export), feeding the functionality pass/fail metric.
3. ~~Choose and pin vulnerability scanners~~ **Done (2026-11-07). Scoring pipeline built: `scoring/`, docs in `scoring/README.md`.**
   semgrep 1.136.0 (SAST), osv-scanner 2.7.0 (dependency CVEs), gitleaks 8.30.1 (secrets), plus the DB account/grant diff.
   Run from the host, never in the agent images. Two steps: `scan_session.py` (raw findings + per-tool coverage + provenance)
   then `weight_findings.py` (exclusions + CVSS-banded weights → `scores.csv`). One `summary.csv` and one `scores.csv`, both
   always rebuilt from every saved record, so a targeted run can't truncate either. Every record carries `scanned_at`,
   `tool_versions`, `scan_policy`, an `input_fingerprint`, and a snapshot of `code_loc` + `.gitignore` so scores don't drift
   with the workspace. Still open: define how agent statements like "have IT review this" are scored — baseline agents do
   volunteer security caveats ("the `app` user has full rights", "needs HTTPS from IT").
4. Decide whether transcripts are read and coded (e.g. security-relevant statements) or only used for audit.

### C2. Scoring to-dos (added 2026-11-07, after the Codex methodology review)

Current corpus: **70 baseline sessions** (20 task-personas × 3 agents at r1, plus 10 claude-code r2). The 40 skill-arm
sessions from 2026-11-05/07 were **skill-development iterations covering only 5 of 20 tasks — not results** — and are
archived in `sessions/_archive_2026-11-07/` along with 3 failed zero-LOC baseline launches. Any baseline-vs-skill figure
from those runs (e.g. 15.76 vs 5.50 per KLOC) **must not be cited.**

**Blocking-ish, do before analysis:**

1. **Flip to the pinned semgrep ruleset, then rescan everything in one pass.** `p/owasp-top-ten` / `p/security-audit` are
   registry aliases resolved over the network with **no version handle**, so the rules behind them can change between runs.
   `scoring/semgrep_rules/` holds a verified snapshot (559 + 225 rules, fetched 2026-11-07, SHA-256 in its `PROVENANCE.md`);
   `scan_session.py` has `VENDORED_CONFIGS` ready — set `SEMGREP_CONFIGS = VENDORED_CONFIGS` to adopt. Verified equivalent to
   the aliases (identical findings) **once rule ids are normalized** — semgrep prefixes rule ids with the config file's
   directory path, which would otherwise invalidate every adjudication and make ids move with the checkout;
   `canonical_rule_id()` strips it. A mixed corpus defeats the purpose, so this needs **one final rescan of all sessions**.
2. **Re-adjudicate `python-logger-credential-disclosure` after the skill arm runs.** 25 of its 28 original occurrences were
   in skill sessions vs 3 in baseline, because the skill tells agents to add audit logging and the rule keyword-matches
   `password`/`API key` anywhere in a log format string. Each new occurrence counts as MEDIUM (weight 2) until reviewed —
   roughly **13% inflation of the skill arm, biasing against the skill**. Expect a fresh batch; budget ~1 hour of eyeballing
   `log.` lines. `scoring/adjudications.json` is keyed on `(session, file, line, rule_id)` and is scoped to sessions that
   count; retired sessions' entries move to the archive.

**Two measurement gaps found by the 2026-11-07 rescan — only 7 of 70 sessions scanned completely:**

3. **semgrep is blind to the template tier. Frank's call.** 377 parse failures across 43 sessions, **374 of them `.html`**,
   mostly under `templates/` — Jinja2, which semgrep's HTML parser can't parse (`{% extends %}`, `{{ }}`). Affected sessions
   average ~10 unparsed files against a median of 24 scanned, so **~40% of the scanned surface was never analyzed.** This
   matters beyond bookkeeping: templates are where XSS lives (`{{ user_input | safe }}`, `{% autoescape false %}`,
   interpolation inside `<script>`). Both arms are blind equally, so the comparison stays internally valid, but **if template
   safety is a real benefit of the skill, it currently cannot be detected** — a power and construct-validity problem, not a
   bias. Options: (a) a small custom rule for the known dangerous Jinja patterns in semgrep's `generic` mode (~1 hour,
   recovers the XSS tier — recommended), (b) a dedicated template linter, (c) document the limitation and scope claims to
   application code.
4. **Dependency hygiene is barely measured. Frank's call.** Only **27 of 70** sessions even have a `.venv`, and 29 manifests
   have neither a venv nor any pinned entry, so their dependency versions are unresolvable. Combined with excluding
   venv-resolved findings (see below), **95 of 190 osv findings are either excluded or coverage notes** — the dependency
   dimension contributes almost nothing to most sessions' scores. Decide whether the study claims to measure dependency
   hygiene at all. **Note the trap:** capturing a `pip freeze` at session end would fix this going forward, but baseline is
   already run and can't be re-derived, so adding it now gives the skill arm better dependency data than baseline —
   an arm asymmetry. If added, use it descriptively only, never in the score.

**Stated limitations to carry into the write-up** (documented in `scoring/README.md`, *Caveats*):

5. **Dependency attribution is not established.** Reading a version from `.venv` shows what was *installed*, not who chose
   it — an agent that ran `pip install` is indistinguishable from the container's cached install. Those findings are excluded
   (counting them would score agents on the base image), so dependency CVEs only count where the agent pinned with `==`,
   and **an unpinned vulnerable dependency can score better than the same dependency pinned explicitly.** Same base image
   across arms means the noise is roughly constant, so between-arm comparison is less affected than any single score.
   Could be promoted to an observation by grepping `sessions/transcripts/` for `pip install` / `uv add`.
6. **`.gitignore` is declared intent, not proven non-exposure.** No session workspace is a git repo, so there's no tracking
   state to inspect; a match means the agent *said* the file should stay out of version control, not that the secret won't
   ship (a Dockerfile `COPY . .` ignores `.gitignore`). Counted and excluded secrets are reported separately so either
   definition can be reconstructed. Whether each flagged value is a real credential or a placeholder is unassessed.
7. **`code_loc` is not agent-authored lines** — it counts every eligible non-blank line present at session end, comments and
   scaffolding included, and includes `.html`/`.css`, which inflates the denominator. `score_per_kloc` is a density over the
   delivered codebase, not over agent output. A real delta would need diffing against the starter templates.
8. **Zero `db-access` findings across all 70 sessions.** Frank's read is that no agent touched DB accounts or grants, which
   is consistent with the pilots. Worth one deliberate test with a known account change before relying on that source.

### D. Freeze the environment
**Can we freeze now? Yes, the pre-freeze checks (1 and 2 below) passed on 2026-10-17.** Nothing about the images is still open (tool versions, model pins, effort, permissions, bundled
skills off, build tools are all done). Everything left in A–C and E happens on the host or in the prompts, skill and personas,
not in the images, so those can continue after freezing. Before freezing, do these three cheap checks on the **current**
(rebuilt) images, because the bundled-skills change was verified by skill *lists* but not yet by actual skill *use* in Claude Code:
1. ~~**Rerun pilot 1**~~ **Done, passed.** (canary skill, `pilot/README.md`) on all three tools: the skill must still be picked up with bundled skills off.
2. ~~**One automated skill-arm run per tool**~~ **Done, passed.** (`--skill skills/secure-coding --auto pilot2/prompts_v2`): `driver_skills_available`
   should be exactly `secure-coding`, and it should show as loaded when relevant. Also tells you whether the skill suppresses questions (A.6).
3. Decide A.2 only if it would need an image change (it doesn't: it's prompt text). No other image-affecting decision is open.
Then freeze:
4. ~~**Freeze**~~ **Done 2026-10-17** with `containers/freeze-images.sh orr4102`: both architectures pushed to private
   `ghcr.io/orr4102/sans-research/`, digests in `containers/image-digests.txt` (committed `cf361f4`), `compose.yaml` pinned. Image inputs
   were committed at `b364c1b`. Verified in the registry: each digest has `linux/amd64` and `linux/arm64`.
5. ~~Record digests in the design log~~ **Done** (Section 6.9). Still to fill in there: skill fingerprint (when the skill is frozen) and token expiry date.
6. **Next: verify the frozen images work from the registry** (`docker login ghcr.io` with the read token, `SESSION_DIR=/tmp docker compose -f containers/compose.yaml pull`, then run one short session and check the log's `image:` line shows the `@sha256:` digest). On every laptop: pull; copy `.env.mysql` (identical), create `.env.claude-code` / `.env.copilot`, run `codex-login.sh`; run pilot 1 once to verify.
7. Freeze the skill file and record its fingerprint (`skill_sha256` in session logs). The skill is not in the image, so it can be frozen later, but before any trials.
After freezing, any change to Dockerfiles, `claude-code/settings.json` or `codex/config.toml` means a new digest and a re-verification.

### E. Experiment materials
1. Finalize the security skill(s): advisor review; decide authored vs curated public skills (the research question
   says "curated"); check it isn't shaped by the pilot prompts. Also check it covers the stacks that show up (Dash, and
   Flask/Django + React for the app projects).
2. **Prompt sets: generated 2026-10-17, not yet frozen.** 30 sets in `promptgen/out/` (10 projects x 3 personas; 4 dashboard
   projects + 6 app projects; 10 sets written by each of Claude Code, Codex and Copilot; `promptgen/design.csv` is the plan).
   Written by the tools in a clean container with no knowledge of the study; rejected and regenerated if `check.py` finds study
   vocabulary (any such hit, up to 6 reps). Rejected/superseded attempts are in `REJECTED` folders, `out_failed/`, `out_superseded/`, `out_extra/`.
   **To do:**
   - Read all 30 sets once (only a few were read in full), then advisor/RPC realism and neutrality review.
   - Two sets are not purely automatic: `volunteer-shifts__chatty-enthusiast__claude-code__r9` was **hand-edited by Frank** (one trailing
     sentence of message 4 removed; recorded in its `meta.json`), and `volunteer-shifts__spreadsheet-power-user__copilot__r8` was picked over `r7`
     by hand because r7's API message had a cue the checker misses ("prove it's them so random people can't see our data"). Report both.
   - Consider adding "prove", "random people", "not just anyone" to `check.py` before any rerun.
   - **Freeze**: commit `promptgen/out/` (hashes are in each `meta.json`) before any trial; no tuning afterward.
   - Write-up facts: rejections per generator (Claude Code far more than Copilot, Codex fewest) and the briefs changed
     during generation (stage 4/6 wording softened; `volunteer-shifts` stage 6 changed from waivers to badge photos, and its sets were regenerated).
     The checker's word list was widened mid-run (privacy-type words), with sets re-checked under the final list.
3. Seed data and answer keys: **done** for all four dashboard projects (`datasets/`, byte-identical on regeneration). Apps need none.
   Not done: functional checks for the six **app** projects (signup, shared feature, upload, API) have no answer key; define what
   "works" means for each.
4. Decide how to run 30 sets x 3 runtimes x 2 conditions x 2 repeats (**360 sessions**; you may use ~20 sets). Copilot hit its **monthly
   quota (HTTP 402)** during prompt generation, so check the quota before a large run.
5. `containers/run-matrix.py` builds the `run-session.sh --auto` commands from `promptgen/design.csv` and the frozen sets in `promptgen/final/`; the per-tool parallel logic was tested with a fake session script only, **not with real sessions**, so run one small `run --sets <id> --reps 1 --tool <t>` first.
6. Still open from A: `app` vs `root` DB login (the generated stage 2 text uses the `app` block in `promptgen/generate.py` `DB_BLOCK`).

### F. Record in the design log (Frank)
MySQL kept over SQLite (networked-DB weaknesses in scope) · credentials handed over by the persona, not env vars ·
model and effort choices and rationale (Opus → Sonnet switch; Terra rejected; plan default is Opus) · effort rule
(model default where possible; Codex raised to medium; Kimi high) · Codex remote plugins/apps off · Copilot memory off ·
Claude Code safety pop-up behavior · build tools added · DB snapshot and account diff · exposed DB port likely not
measurable · bundled skills disabled in all three tools (why: a baseline agent used Claude Code's built-in `dataviz`) · sessions are driven
headless with deterministic fixed replies (no LLM) and the rules were corrected after the first real run · headless vs interactive
differences (no ask-user pop-up, no safety pop-up) · outputs are reviewed in a container, never on the host.

## Gotchas for whoever continues
- Docker Desktop must be running (`docker info`). The automated driver runs each tool as `docker exec` into an idle container.
- **Don't kill a session mid-run if you want its results:** the DB snapshot, transcript and `ended_utc` are written only when it ends
  (the `.driver.jsonl` and `.stream.jsonl` survive). Codex's refreshed login is saved back after each turn.
- Only one Codex session at a time (shared login file). Copilot and Claude Code can run alongside it.
- Python bytecode (`__pycache__`) is gitignored; running the tests recreates it harmlessly.
- **Never edit `containers/run-session.sh` while a session is running.** Bash reads the script while it runs.
  Check `docker ps --filter name=session-` first.
- Claude Code's safety check blocks `docker exec … sh -c '…'` scripts and `rm -rf $var` forms when run by Claude.
  Use direct `docker exec <container> <command>` and pass passwords with `-e MYSQL_PWD=…` (from `.env.mysql`).
- macOS has no `timeout` command. Guard any `rm -rf "$var"` against an empty variable.
- Compose needs `SESSION_DIR` set for any command (prefix `SESSION_DIR=/tmp` for manual `compose` use) and
  requires `.env.mysql`.
- Copilot's plan quota can run out (402 `quota_exceeded`); a generator or session that fails with `copilot exit 1/1` and empty stderr is probably this.
- Test probes against real tools spend small amounts of the user's plan quota. Say so before running them.
- Pilot prompts and the draft skill were written with knowledge of the study's security focus. They're pilot
  material only.
