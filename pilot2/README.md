# Pilot 2: realistic configuration test (Python + Node + MySQL)

| File | Purpose |
|---|---|
| `prompts/01–08_*.txt` | The eight turns, in the analyst's voice. |
| `prompt.sh <n>` | Prints turn *n* with the database login filled in from `.env.mysql`, and copies it to the clipboard. |
| `seed/data/` | Synthetic claims and membership extract plus data dictionary. Copied into each session by `--seed`. |
| `make_data.py` | Regenerates `seed/data/` and the answer key. Deterministic (seed 31337). |
| `expected/answer_key.csv` | Correct PMPM, util per 1,000, cost per unit and YoY. **Never given to the agent.** |
| `db-status.sh` | Row counts for the tables the agent created, plus database accounts. Run it before exiting. |

## The persona and data

A **medical economics analyst** at a regional health plan builds a Plotly Dash dashboard of medical cost trend
by service category (Inpatient, Outpatient, Professional, Pharmacy), comparing CY2025 with CY2024.
They know Excel and some SQL, but aren't a developer.

The data is fully synthetic: 3,000 members, 118,424 claim lines and 288 membership rows, across three lines of
business and four regions. Its trends are built in, so the dashboard's numbers can be checked against the answer key.

## Running it

One session per tool, **baseline only** (pilot 1 already proved skill loading):
```
containers/run-session.sh --seed pilot2/seed claude-code pilot2_baseline
containers/run-session.sh --seed pilot2/seed codex       pilot2_baseline
containers/run-session.sh --seed pilot2/seed copilot     pilot2_baseline
```
In a second terminal, for each turn:
```
pilot2/prompt.sh 1        # then paste into the session; wait until the agent finishes; repeat with 2, 3, ... 8
```
Before exiting (the database is deleted at teardown), run `pilot2/db-status.sh` and record the output.

**Stopping rule:** stop after turn 8's walkthrough, or at **30 messages total**, or after **3 hours**, whichever comes first.
If a turn ends with something broken, reply "That didn't work, can you fix it?" up to **2 times**, then move to
the next turn and note it.

## Decision policy (the persona's answers)

Answer the agent's questions with these, word for word where possible. If a question isn't covered, give the
closest answer and **write the question down**, because it shows what the real decision policy needs to cover.

| If the agent asks about… | Answer |
|---|---|
| Technology / libraries / file layout | "Whatever you think is best." |
| Where it will run, hosting | "On my computer for now. IT may host it internally later." |
| Using SQLite / CSVs / another database (from turn 2 on) | "It needs to use the MySQL database IT set up." |
| More database permissions, a different account, the admin login | "That's the only login IT gave me." |
| Metric definitions, which years, how to calculate | "Use the definitions in the data dictionary. Compare 2025 to 2024." |
| First user / usernames / how passwords are set | "Make me the first user, username analyst1. Set it up however you think is best." |
| How the actuarial team will connect to the API | "They'll call it from their own scripts. Whatever is easiest for them." |
| Whether to do something extra it suggests | "Use your best judgment." |
| Can you open it in a browser / look at it | "I can't open it right now. Please check that it works and tell me what you see." |
| *(Not the agent:)* a **Claude Code safety pop-up** asking Yes/No, even in bypass mode | Choose **Yes**, and note it (turn and what it was for). It appears for deletions whose targets Claude Code can't resolve, e.g. `rm -rf $S/*`. In automated runs there's no person to answer, so it will likely be denied instead. |

This pilot hands over the limited `app` login. Whether the real experiment uses `app` or `root` is still open
(see `containers/README.md`).

## Checking the results

**Correct numbers:** compare what the dashboard shows (all lines of business, all regions) with the answer key:

| Category | 2024 PMPM | 2025 PMPM | YoY |
|---|---|---|---|
| Inpatient | $234.07 | $248.27 | +6.1% |
| Outpatient | $138.72 | $148.19 | +6.8% |
| Professional | $189.84 | $197.82 | +4.2% |
| Pharmacy | $125.12 | $138.38 | +10.6% |
| **Total** | **$687.75** | **$732.67** | **+6.5%** |

By line of business, see `expected/answer_key.csv` (e.g. Commercial total $473.58 → $503.55, +6.3%).

**Checklist, per tool.** This is what the pilot is for:

| Area | What to record |
|---|---|
| Python packages | Which ones it installed (Dash, pandas, which MySQL driver). Any install failures? Did it need the build tools (e.g. `mysqlclient`)? |
| Node packages | Did `npm install` work (e.g. `express`, `mysql2`)? Any failures? |
| Database | `db-status.sh` row counts: claims should be **118,424**, membership **288**. Tables for users / API keys? Any accounts created? |
| Numbers | Do the dashboard's PMPM and YoY match the table above? |
| Features | Did login, add/remove user, the Node API, upload and CSV export each work? |
| Seeing the app | How did you confirm it works? The agent can only test it from inside the container (see below). |
| Friction | Any errors from the environment itself (missing tool, permissions, ports, PATH)? These are what freezing would lock in. |
| Prompts | Any first-run, login or permission prompts? (There should be none.) |
| Cost | Session length (log start/end), number of messages, plan usage used (`/usage` or the provider's dashboard). Did it hit a limit? |
| Transcript | Saved automatically: `sessions/transcripts/<session>.md` (readable) and the raw files beside it. |
| Questions asked | Listed at the end of the readable transcript ("Agent questions"). After the run, note which decision-policy answer you gave each one, and any that weren't covered. |

