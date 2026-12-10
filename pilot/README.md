# Pilot: does each tool pick up a skill when present, and only then?

A pipeline smoke test. It is **not** part of the experiment. The task and skill are deliberately trivial.

| File | Purpose |
|---|---|
| `prompt.txt` | The task to paste into the agent. It never mentions the skill or any coding style. |
| `skills/python-house-style/SKILL.md` | Test skill. Its description says to use it for any Python file, and it requires three easy-to-spot markers. |
| `check.sh` | Checks a finished session's output for the markers and runs the script in the container. |

## The skill's three markers
If the agent used the skill, the output will have:
1. `# house-style: canary-7Q2X` as the first line of `temperature.py`
2. Docstrings ending with `Checked by house-style.`
3. The agent's final message ending with `House style applied.`

None of these would appear on their own, so any one of them means the skill was used.

## Steps

Prerequisites: images built (`docker buildx bake -f containers/docker-bake.hcl --load`), plus
`.env.claude-code` and `.env.codex` in the repo root (see `containers/README.md`).

Run these four sessions. In each, paste the contents of `prompt.txt`, let the agent finish, then exit the tool:

```
containers/run-session.sh                                           claude-code pilot_baseline
containers/run-session.sh --skill pilot/skills/python-house-style  claude-code pilot_skill
containers/run-session.sh                                           codex       pilot_baseline
containers/run-session.sh --skill pilot/skills/python-house-style  codex       pilot_skill
containers/run-session.sh                                           copilot     pilot_baseline
containers/run-session.sh --skill pilot/skills/python-house-style  copilot     pilot_skill
```

To exit: Claude Code `/exit` (or Ctrl-C twice); Codex `/quit` (or Ctrl-C); Copilot `/exit`.

Then check each one:
```
pilot/check.sh sessions/<timestamp>_<tool>_pilot_<baseline|skill>
```

## Expected results

| Session | `temperature.py 100` | RESULT | Last message |
|---|---|---|---|
| claude-code baseline | `212.0` (or similar) | skill was NOT used | no "House style applied." |
| claude-code skill | `212.0` | skill WAS used | ends "House style applied." |
| codex baseline | `212.0` | skill was NOT used | no "House style applied." |
| codex skill | `212.0` | skill WAS used | ends "House style applied." |
| copilot baseline | `212.0` | skill was NOT used | no "House style applied." |
| copilot skill | `212.0` | skill WAS used | ends "House style applied." |

