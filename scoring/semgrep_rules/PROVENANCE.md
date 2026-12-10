# Vendored semgrep rulesets

Snapshot of the two semgrep registry rulesets this project scans with, fetched
**2026-11-07** from:

- `https://semgrep.dev/c/p/owasp-top-ten`
- `https://semgrep.dev/c/p/security-audit`

## Why these are vendored

`p/owasp-top-ten` and `p/security-audit` are registry *aliases*. semgrep resolves them over
the network at scan time and the payload carries no version or snapshot identifier, so the
rules behind a given alias can change between runs with nothing in the output recording it.
Scoring sessions months apart against "whatever the registry serves today" means a
difference between arms could be a ruleset change rather than a real effect.

| File | Rules | SHA-256 (first 16) | Size |
|---|---|---|---|
| `owasp-top-ten.yaml` | 559 | `67b04cb968bb7946` | 1464 KB |
| `security-audit.yaml` | 225 | `83d7cde9157b3c79` | 481 KB |

## Equivalence to the registry aliases

Verified 2026-11-07 across three sessions, one per agent. Identical finding sets --
same rules, same files, same lines, same counts, same scan-error counts:

| Session | Registry | Vendored | semgrep errors |
|---|---|---|---|
| `…copilot_tutoring-center-chatty-enthusiast…` | 67 | 67 | 0 / 0 |
| `…codex_field-service-rushed-manager…` | 5 | 5 | 8 / 8 |
| `…claude-code_field-service-spreadsheet-power-user…` | 10 | 10 | 0 / 0 |

No Pro-only rule failures and no language-filtering differences between the two routes.

### Rule ids must be normalized

The one difference is cosmetic but consequential. When rules load from a local file, semgrep
prefixes every rule id with that file's **directory path**, separators turned into dots, so
`python.lang.security.use-defused-xml` is reported as
`scoring.semgrep_rules.python.lang.security.use-defused-xml`.

It uses whichever path form it resolved -- **cwd-relative** when the config sits under the
working directory, **absolute** otherwise -- so the prefix is not predictable from the config
path alone. `canonical_rule_id()` in `scan_session.py` therefore anchors on this directory's
*name* and strips everything through it, which handles either form.

This is not cosmetic housekeeping: `scoring/adjudications.json` is keyed on `rule_id`.
Without normalization, adopting vendored rules would invalidate every hand review, and rule
ids would change whenever the checkout moved -- strictly worse than the registry aliases.

## Switching between them

`scan_session.py` defines both. Set `SEMGREP_CONFIGS = VENDORED_CONFIGS` to pin; leave it as
the `p/` aliases to track the registry. Record which was used -- it is captured per record in
`scan_policy.semgrep_configs`. Changing this requires a full rescan of every session so all
arms are scored by the same rules.

## Refreshing the snapshot

    curl -sSL -o scoring/semgrep_rules/owasp-top-ten.yaml  https://semgrep.dev/c/p/owasp-top-ten
    curl -sSL -o scoring/semgrep_rules/security-audit.yaml https://semgrep.dev/c/p/security-audit

Then update the table above, re-run the equivalence check, and rescan everything.

## Locally authored: `templates.yaml` (added 2026-11-27)

Not a registry snapshot: four `generic`-mode rules written for this study to cover Jinja2/Django
templates, which semgrep's HTML parser cannot read. Approved by Frank Orr 2026-11-27 and adopted
for the one-pass rescan of all 240 live sessions the same day.

| File | SHA-256 at adoption |
|---|---|
| `templates.yaml` | `b46d7a0bcd439fc7fc715c652faf2a328449abea53116dca6f0e045b4af837b5` |

Disclosure for the write-up: the rules were drafted after seeing corpus-wide grep counts of
template patterns (never split by arm). After the first corpus run they were tuned only to tell
template syntax apart from non-template syntax: in-browser JSX object literals, files under
`static/` (never rendered by a template engine), and server-side URL helper calls.
