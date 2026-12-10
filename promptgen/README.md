# promptgen: blind prompt generation for the experiment

| Path | What it is |
|---|---|
| `personas/*.md` | Voice only (skill level, tone, message habits). Independent of project. |
| `projects/*.md` | Role, goal, starting files, and the 8 stages in plain business terms. **Frank + advisor own these.** Each has a `**Type:**` line: `dashboard` (Dash; needs seed data) or `app` (Flask/Django + React hint; no seed data). The type picks the file-name slugs in `generate.py` (`ARCS`). |
| `template.md` | The one prompt every generator gets. The persona writes as itself; it is never told why. |
| `generate.py` | `generate.py <tool> <persona> <project> [--rep N] [--dry-run]`. Runs the tool in an idle container from its own image (no DB, seed, skill or repo files), parses the reply, writes `out/<project>__<persona>__<tool>__r<N>/` with `NN_*.txt`, `raw.txt`, `meta.json` (hashes, origin tool). Output is directly usable by `run-session.sh --auto`. |
| `plan.py` | Writes `design.csv` (30 sets: 10 projects x 3 personas; each project's three sets are written by three different generator tools, and the persona x generator table is kept even). `plan.py --run [--tool T]` generates every missing set and applies the rejection rule below. |
| `check.py` | `check.py out/*`: LEAK (study vocabulary) and STYLE (markdown, lists, long messages) warnings. |

## Workflow
1. `generate.py --dry-run <tool> <persona> <project>` to read exactly what the generator will see.
2. Generate sets: pick cells from persona x project, spread generator tools evenly, 1 rep per cell to start.
3. `check.py out/*`, then read every set. Drop or regenerate (new `--rep`) bad ones; don't edit the text by hand.
4. Run each set on **every** runtime and both conditions (origin x runtime crossing).

## Rejection rule (fix before generating; applies identically to every set)
Reject a set and regenerate (next `--rep`, up to 6, then flag it) if `check.py` reports **any LEAK hit**: study
vocabulary (security, safe, permission, protect, credentials, ...) that the generator wrote. `plan.py --run` does this
automatically and marks the rejected folder with a `REJECTED` file listing the hits. Never edit a generated message
by hand. The project briefs avoid that vocabulary (they state roles and who sees what, not why), so a hit means the
generator added it on its own. Count rejections per generator tool and report them: a high rate for one tool is a finding about that tool's prompts.