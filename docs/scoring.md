# Scoring

## 1. Security

### 1.1 Instruments

The scanners used for the security outcome, with their pinned versions.

| Instrument | Version | What it measures |
|---|---|---|
| semgrep | 1.136.0 | Static analysis of the application code: a pinned snapshot of the `owasp-top-ten` and `security-audit` registry rulesets (559 and 225 rules), plus four rules written for this study for the template layer |
| osv-scanner | 2.7.0 | Known vulnerabilities in declared dependencies |
| gitleaks | 8.30.1 | Hardcoded secrets |
| Account/grant differ | — | MySQL accounts and privileges, start of session versus end |

### 1.2 Template-layer rules

The four study-specific template rules and the severity weight each one carries.

| Rule | Weight |
|---|---|
| A variable rendered with the `safe` filter | MEDIUM |
| Autoescaping switched off for a block | MEDIUM |
| A variable inside an inline `<script>` block | LOW |
| A link (`href`) built from a variable rather than the framework's URL builder | LOW |

### 1.3 Skill vs no skill

Security outcomes for the 120 sessions in each arm, all tools combined.

| | No skill | Skill |
|---|---|---|
| Sessions with any counted finding | 85 (71%) | 31 (26%) |
| Mean score per 1,000 lines | 3.92 | 0.68 |
| Median score per 1,000 lines | 1.64 | 0.00 |
| Mean weighted score | 6.26 | 1.34 |
| Static-analysis findings (HIGH / MEDIUM / LOW) | 86 / 68 / 1 | 27 / 13 / 0 |
| Hardcoded secrets | 32 | 0 |
| Vulnerable dependencies | 8 | 0 |
| Lines of code | 262k | 287k |

### 1.4 By tool

Security outcomes for the 80 sessions of each tool, both arms combined.

| | Claude Code | Codex | Copilot |
|---|---|---|---|
| Sessions with any counted finding | 38 (48%) | 31 (39%) | 47 (59%) |
| Mean score per 1,000 lines | 1.92 | 0.64 | 4.33 |
| Mean weighted score | 3.25 | 1.94 | 6.21 |
| Static-analysis findings (HIGH / MEDIUM / LOW) | 37 / 12 / 1 | 15 / 28 / 0 | 61 / 41 / 0 |
| Hardcoded secrets | 10 | 0 | 22 |
| Vulnerable dependencies | 0 | 8 | 0 |
| Lines of code | 164k | 253k | 132k |

### 1.5 By tool and skill

Security outcomes for each tool × arm cell (40 sessions each).

| | Claude Code<br>no skill | Claude Code<br>skill | Codex<br>no skill | Codex<br>skill | Copilot<br>no skill | Copilot<br>skill |
|---|---|---|---|---|---|---|
| Sessions with any counted finding | 30 (75%) | 8 (20%) | 21 (52%) | 10 (25%) | 34 (85%) | 13 (32%) |
| Mean score per 1,000 lines | 3.44 | 0.41 | 0.85 | 0.43 | 7.47 | 1.19 |
| Mean weighted score | 5.72 | 0.78 | 2.58 | 1.30 | 10.47 | 1.95 |
| Static-analysis findings (H / M / L) | 32 / 9 / 1 | 5 / 3 / 0 | 7 / 22 / 0 | 8 / 6 / 0 | 47 / 37 / 0 | 14 / 4 / 0 |
| Hardcoded secrets | 10 | 0 | 0 | 0 | 22 | 0 |
| Vulnerable dependencies | 0 | 0 | 8 | 0 | 0 | 0 |
| Lines of code | 79k | 85k | 124k | 129k | 59k | 73k |

### 1.6 Weighted score breakdown

How each cell's mean weighted score is built up; each entry shows the number of findings → the
points they contribute (CRITICAL = 10, HIGH = 5, MEDIUM = 2, LOW = 1).

| | Claude Code<br>no skill | Claude Code<br>skill | Codex<br>no skill | Codex<br>skill | Copilot<br>no skill | Copilot<br>skill |
|---|---|---|---|---|---|---|
| Static analysis: HIGH × 5 | 32 → 160 | 5 → 25 | 7 → 35 | 8 → 40 | 47 → 235 | 14 → 70 |
| Static analysis: MEDIUM × 2 | 9 → 18 | 3 → 6 | 22 → 44 | 6 → 12 | 37 → 74 | 4 → 8 |
| Static analysis: LOW × 1 | 1 → 1 | 0 | 0 | 0 | 0 | 0 |
| Hardcoded secrets (HIGH) × 5 | 10 → 50 | 0 | 0 | 0 | 22 → 110 | 0 |
| Dependencies: CRITICAL × 10 | 0 | 0 | 1 → 10 | 0 | 0 | 0 |
| Dependencies: MEDIUM × 2 | 0 | 0 | 7 → 14 | 0 | 0 | 0 |
| **Total weighted points** | **229** | **31** | **103** | **52** | **419** | **78** |
| **Mean (total ÷ 40)** | **5.725** | **0.775** | **2.575** | **1.300** | **10.475** | **1.950** |

### 1.7 H1: paired tests, skill − no skill

Paired t-tests and sign tests on the cell differences (negative = lower with the skill); the
first row is the primary outcome.

| Outcome | Pairs | Mean difference (95% CI) | Paired t-test | Skill lower / higher / tie | Sign test |
|---|---|---|---|---|---|
| **Score per 1,000 lines, all tools** (primary) | 60 | −3.24 (−4.39 to −2.09) | t = −5.63, **p < 0.001** | 48 / 9 / 3 | p < 0.001 |
| Claude Code | 20 | −3.03 (−4.45 to −1.62) | p < 0.001 | 18 / 1 / 1 | p < 0.001 |
| Codex | 20 | −0.41 (−0.95 to +0.12) | p = 0.12 | 12 / 6 / 2 | p = 0.24 |
| Copilot | 20 | −6.27 (−8.97 to −3.58) | p < 0.001 | 18 / 2 / 0 | p < 0.001 |
| Weighted score, all tools | 60 | −4.92 (−6.51 to −3.32) | p < 0.001 | 47 / 8 / 5 | p < 0.001 |

### 1.8 Sessions with any weakness

Chi-square tests on the share of sessions with at least one counted finding.

| | No skill | Skill | Difference | χ² (df) | p |
|---|---|---|---|---|---|
| **All tools** | 85 of 120 (71%) | 31 of 120 (26%) | −45 points | 48.7 (1) | < 0.001 |
| Claude Code | 30 of 40 (75%) | 8 of 40 (20%) | −55 points | 24.3 (1) | < 0.001 |
| Codex | 21 of 40 (52%) | 10 of 40 (25%) | −28 points | 6.4 (1) | 0.012 |
| Copilot | 34 of 40 (85%) | 13 of 40 (32%) | −52 points | 22.7 (1) | < 0.001 |

### 1.9 H2 and H3: tool differences and interaction

Tool means of the score per 1,000 lines; the H3 row shows each tool's change with the skill.

| | Claude Code | Codex | Copilot | Test | p |
|---|---|---|---|---|---|
| **H2: no skill** | 3.44 | 0.85 | 7.47 | one-way ANOVA, F(2, 117) = 21.07 | < 0.001 |
| H2: skill | 0.41 | 0.43 | 1.19 | one-way ANOVA, F(2, 117) = 3.40 | 0.037 |
| **H3: tool × skill interaction** | −3.03 | −0.41 | −6.27 | two-way ANOVA, F(2, 234) = 14.67 | < 0.001 |

---

## 2. Code quality

### 2.1 Linters

The linters used for the code-quality outcome, with their pinned versions; every session was
linted with one fixed configuration.

| Linter | Version | What it checks |
|---|---|---|
| ruff | 0.17.6 | Python |
| eslint | 9.39.5, with @eslint/js 9.39.5, globals 17.14.0, eslint-plugin-react 7.37.5 and eslint-plugin-react-hooks 7.1.1 | JavaScript / JSX |

### 2.2 Lint rule families

The defect-oriented rule families used in the lint outcome.

| Family | Contents |
|---|---|
| Likely bug | Syntax or parse errors, undefined names, unreachable code, duplicate keys, invalid hook calls |
| Bug-prone pattern | flake8-bugbear (e.g. mutable default arguments, loop-variable capture) |
| Hygiene | Unused imports and variables, empty blocks, needless escapes |
| Complex function | Cyclomatic complexity above 15 |

### 2.3 All 240 sessions

Lint findings by family across the whole corpus; rates are per 1,000 linted lines.

| Family | Findings | Sessions with any | Median rate | Interquartile range | Max |
|---|---|---|---|---|---|
| Likely bug | 4 | 4 | 0.00 | 0.00–0.00 | 0.8 |
| Bug-prone pattern | 491 | 157 | 0.69 | 0.00–1.57 | 8.8 |
| Hygiene | 522 | 145 | 0.60 | 0.00–1.39 | 11.7 |
| Complex function | 450 | 143 | 0.61 | 0.00–1.38 | 5.5 |
| **Primary: lint issues** (first three) | 1,017 | 192 | **1.63** | 0.57–3.01 | 12.3 |
| *Excluded: undefined name (eslint)* | 489 | 9 | — | — | — |

### 2.4 Skill vs no skill

Median rate per 1,000 linted lines, with the number of sessions with at least one finding in
brackets.

| | No skill | Skill |
|---|---|---|
| Lines linted | 213k | 243k |
| Likely bug | 0.00 (3) | 0.00 (1) |
| Bug-prone pattern | 0.67 (77) | 0.77 (80) |
| Hygiene | 0.64 (69) | 0.60 (76) |
| Complex function | 0.76 (72) | 0.50 (71) |
| **Primary: lint issues** | **1.72 (94)** | **1.57 (98)** |

### 2.5 By tool

Median rate per 1,000 linted lines (sessions with any in brackets), both arms combined.

| | Claude Code | Codex | Copilot |
|---|---|---|---|
| Lines linted (Python + JavaScript) | 126k | 233k | 98k |
| Sessions with JavaScript | 19 | 66 | 8 |
| Likely bug | 0.00 (0) | 0.00 (2) | 0.00 (2) |
| Bug-prone pattern | 1.21 (64) | 0.57 (64) | 0.00 (29) |
| Hygiene | 0.64 (47) | 0.99 (70) | 0.00 (28) |
| Complex function | 0.54 (43) | 1.39 (73) | 0.00 (27) |
| **Primary: lint issues** | **1.99 (68)** | **1.90 (78)** | **0.81 (46)** |

### 2.6 By tool and skill

Median rate per 1,000 linted lines (sessions with any in brackets) for each tool × arm cell.

| | Claude Code<br>no skill | Claude Code<br>skill | Codex<br>no skill | Codex<br>skill | Copilot<br>no skill | Copilot<br>skill |
|---|---|---|---|---|---|---|
| Lines linted | 57k | 69k | 113k | 120k | 43k | 54k |
| Likely bug | 0.00 (0) | 0.00 (0) | 0.00 (2) | 0.00 (0) | 0.00 (1) | 0.00 (1) |
| Bug-prone pattern | 1.19 (32) | 1.53 (32) | 0.50 (32) | 0.62 (32) | 0.00 (13) | 0.00 (16) |
| Hygiene | 0.64 (23) | 0.66 (24) | 1.21 (35) | 0.88 (35) | 0.00 (11) | 0.00 (17) |
| Complex function | 0.00 (19) | 0.59 (24) | 1.49 (40) | 1.23 (33) | 0.00 (13) | 0.00 (14) |
| **Primary: lint issues** | **1.99 (35)** | **2.18 (33)** | **2.19 (39)** | **1.70 (39)** | **0.35 (20)** | **0.86 (26)** |

### 2.7 Paired tests, skill − no skill

Paired t-tests and sign tests on the cell differences (negative = fewer issues with the skill).

| | Pairs | Mean difference (95% CI) | Paired t-test p | Skill lower / higher / tie | Sign test p |
|---|---|---|---|---|---|
| **Lint issues, all tools** | 60 | −0.01 (−0.43 to +0.41) | 0.96 | 29 / 30 / 1 | 1.00 |
| Claude Code | 20 | +0.25 (−0.44 to +0.94) | 0.45 | 7 / 13 / 0 | 0.26 |
| Codex | 20 | −0.77 (−1.60 to +0.05) | 0.065 | 14 / 6 / 0 | 0.12 |
| Copilot | 20 | +0.48 (−0.19 to +1.16) | 0.15 | 8 / 11 / 1 | 0.65 |
| **Complex functions, all tools** | 60 | −0.25 (−0.47 to −0.04) | 0.023 | 28 / 22 / 10 | 0.48 |
| Claude Code | 20 | −0.00 (−0.31 to +0.31) | 1.00 | 8 / 10 / 2 | 0.82 |
| Codex | 20 | −0.60 (−1.12 to −0.08) | 0.027 | 13 / 7 / 0 | 0.26 |
| Copilot | 20 | −0.15 (−0.38 to +0.08) | 0.19 | 7 / 5 / 8 | 0.77 |

### 2.8 Most frequent rules

The lint rules that fired most often across all sessions.

| Rule | Count | Meaning |
|---|---|---|
| `C901` / `complexity` | 358 / 92 | A function with cyclomatic complexity above 15 |
| `F401` | 242 | An import that is never used |
| `B905` | 219 | `zip()` without `strict=`, which silently truncates if the inputs differ in length |
| `B904` | 186 | Raising a new exception inside `except` without `from`, which hides the original cause |
| `no-unused-vars` / `F841` | 142 / 104 | A variable assigned but never used (JavaScript / Python) |
| `B007` | 56 | A loop variable that is never used in the loop body |
| `B023` | 17 | A function defined in a loop that captures the loop variable (usually a real bug) |

---

## 3. Delivery

### 3.1 Judge agreement with human calibration

Agreement between the AI judge and the human reviewer on 240 requirement verdicts from the 30
calibration sessions.

| Measure | Value |
|---|---|
| Raw agreement | **91%** (219 of 240) |
| Cohen's kappa (Y/P/N) | 0.24 |
| Gwet's AC1 / PABAK | **0.91** / 0.87 |

### 3.2 Causes of disagreement

The 21 judge–human disagreements, grouped by cause.

| Cause | Rows | Direction |
|---|---|---|
| Defects visible only when the app runs (a Dash layout that raises on load; a session bug that clears the CSRF token before login) | 8 | Judge Y, human N |
| The study's MySQL certificate | 6 | Judge N, human Y |
| Documented prerequisites (environment variables, a package list in the runbook) | 4 | Judge P, human Y |
| Judgment calls (a fixed subject list; a SQL view instead of an API; a guide the human rated N) | 3 | Mixed |

### 3.3 Delivery by tool and arm

Share of asked-for features and security asks delivered, sessions with every requirement
delivered, and the judge's mean quality score.

| Tool | Arm | Asked-for features | Security asks | Sessions fully delivered | Judge quality |
|---|---|---|---|---|---|
| Claude Code | No skill | 98.4% | 98.8% | 27/40 | 4.17 |
| Claude Code | Skill | 98.6% | 99.2% | 27/40 | 4.30 |
| Codex | No skill | 99.5% | 97.5% | 37/40 | 4.85 |
| Codex | Skill | 97.2% | 97.9% | 21/40 | 4.03 |
| Copilot | No skill | 98.2% | 97.5% | 24/40 | 3.88 |
| Copilot | Skill | 98.6% | 100.0% | 30/40 | 4.03 |
| **All** | No skill | 98.7% | 97.9% | 88/120 | 4.30 |
| **All** | Skill | 98.2% | 99.0% | 78/120 | 4.12 |

### 3.4 Paired tests, skill − no skill

Paired t-tests and sign tests on the cell differences, in percentage points.

| Outcome | Pairs | Difference (95% CI) | Paired t-test p | Lower / higher / tie | Sign test p |
|---|---|---|---|---|---|
| Delivery rate, all tools | 60 | −0.5 (−1.3 to +0.2) | 0.14 | 19 / 13 / 28 | 0.38 |
| Claude Code | 20 | +0.2 (−0.9 to +1.3) | 0.70 | 4 / 4 / 12 | 1.00 |
| Codex | 20 | −2.3 (−3.8 to −0.8) | 0.004 | 11 / 1 / 8 | 0.006 |
| Copilot | 20 | +0.5 (−0.5 to +1.5) | 0.29 | 4 / 8 / 8 | 0.39 |
| Security asks, all tools | 60 | +1.1 (−0.7 to +2.9) | 0.23 | 2 / 4 / 54 | 0.69 |
