"""
Exact CVSS 3.1 and 4.0 base-score computation from a vector string.

CVSS 4.0 is a line-by-line Python port of FIRST's own reference implementation
(cvss_score.js / metrics.js in https://github.com/FIRSTdotorg/cvss-v4-calculator,
BSD-2-Clause, copyright FIRST/Red Hat/contributors), not a reconstruction from memory --
its MacroVector scoring table has 270 entries and can't be reliably hand-approximated.
The three data tables it depends on (the 270-entry lookup, max_composed, max_severity)
were pulled from that same repo and converted verbatim to JSON (scoring/cvss4_data/).

CVSS 3.1 is the published base-score formula from the CVSS v3.1 specification
(section 7.2) -- simple and unambiguous enough to implement directly.

Both expose score_and_band(vector_string) -> (score: float, band: str), where band is
FIRST's qualitative Severity Rating (same scale for 3.x and 4.0):
  0.0 -> NONE, 0.1-3.9 -> LOW, 4.0-6.9 -> MEDIUM, 7.0-8.9 -> HIGH, 9.0-10.0 -> CRITICAL
"""
import json
import re
from pathlib import Path

_DATA_DIR = Path(__file__).parent / "cvss4_data"
_LOOKUP = json.loads((_DATA_DIR / "cvss_lookup.json").read_text())
_MAX_COMPOSED = json.loads((_DATA_DIR / "max_composed.json").read_text())
_MAX_SEVERITY = json.loads((_DATA_DIR / "max_severity.json").read_text())


def score_to_band(score: float) -> str:
    if score <= 0:
        return "NONE"
    if score < 4.0:
        return "LOW"
    if score < 7.0:
        return "MEDIUM"
    if score < 9.0:
        return "HIGH"
    return "CRITICAL"


def parse_vector(vector: str) -> dict:
    parts = vector.strip().split("/")
    metrics = {}
    for p in parts:
        if ":" not in p or p.startswith("CVSS:"):
            continue
        k, v = p.split(":", 1)
        metrics[k] = v
    return metrics


# ---------------------------------------------------------------------------
# CVSS 3.1 -- published base-score formula (spec section 7.2)
# ---------------------------------------------------------------------------

_V31_AV = {"N": 0.85, "A": 0.62, "L": 0.55, "P": 0.2}
_V31_AC = {"L": 0.77, "H": 0.44}
_V31_PR_UNCHANGED = {"N": 0.85, "L": 0.62, "H": 0.27}
_V31_PR_CHANGED = {"N": 0.85, "L": 0.68, "H": 0.5}
_V31_UI = {"N": 0.85, "R": 0.62}
_V31_CIA = {"H": 0.56, "L": 0.22, "N": 0.0}


def _roundup(x: float) -> float:
    # CVSS spec's Roundup: round to 1 decimal, rounding UP on ties (not banker's rounding)
    int_input = round(x * 100000)
    if int_input % 10000 == 0:
        return int_input / 100000
    return (int_input // 10000 + 1) / 10


def cvss31_score(metrics: dict) -> float:
    scope_changed = metrics.get("S") == "C"
    iss = 1 - (
        (1 - _V31_CIA[metrics["C"]]) * (1 - _V31_CIA[metrics["I"]]) * (1 - _V31_CIA[metrics["A"]])
    )
    if scope_changed:
        impact = 7.52 * (iss - 0.029) - 3.25 * pow(iss - 0.02, 15)
    else:
        impact = 6.42 * iss
    if impact <= 0:
        return 0.0

    pr_table = _V31_PR_CHANGED if scope_changed else _V31_PR_UNCHANGED
    exploitability = (
        8.22 * _V31_AV[metrics["AV"]] * _V31_AC[metrics["AC"]] * pr_table[metrics["PR"]] * _V31_UI[metrics["UI"]]
    )

    if scope_changed:
        return min(_roundup(1.08 * (impact + exploitability)), 10.0)
    return min(_roundup(impact + exploitability), 10.0)


# ---------------------------------------------------------------------------
# CVSS 4.0 -- ported from FIRST's cvss_score.js / metrics.js reference implementation
# ---------------------------------------------------------------------------

_AV_LEVELS = {"N": 0.0, "A": 0.1, "L": 0.2, "P": 0.3}
_PR_LEVELS = {"N": 0.0, "L": 0.1, "H": 0.2}
_UI_LEVELS = {"N": 0.0, "P": 0.1, "A": 0.2}
_AC_LEVELS = {"L": 0.0, "H": 0.1}
_AT_LEVELS = {"N": 0.0, "P": 0.1}
_VC_LEVELS = {"H": 0.0, "L": 0.1, "N": 0.2}
_VI_LEVELS = {"H": 0.0, "L": 0.1, "N": 0.2}
_VA_LEVELS = {"H": 0.0, "L": 0.1, "N": 0.2}
_SC_LEVELS = {"H": 0.1, "L": 0.2, "N": 0.3}
_SI_LEVELS = {"S": 0.0, "H": 0.1, "L": 0.2, "N": 0.3}
_SA_LEVELS = {"S": 0.0, "H": 0.1, "L": 0.2, "N": 0.3}
_CR_LEVELS = {"H": 0.0, "M": 0.1, "L": 0.2}
_IR_LEVELS = {"H": 0.0, "M": 0.1, "L": 0.2}
_AR_LEVELS = {"H": 0.0, "M": 0.1, "L": 0.2}
_LEVELS_BY_METRIC = {
    "AV": _AV_LEVELS, "PR": _PR_LEVELS, "UI": _UI_LEVELS, "AC": _AC_LEVELS, "AT": _AT_LEVELS,
    "VC": _VC_LEVELS, "VI": _VI_LEVELS, "VA": _VA_LEVELS, "SC": _SC_LEVELS, "SI": _SI_LEVELS,
    "SA": _SA_LEVELS, "CR": _CR_LEVELS, "IR": _IR_LEVELS, "AR": _AR_LEVELS,
}


def _m(selected: dict, metric: str) -> str:
    """Effective value of a metric: defaults for undefined optional metrics, modified
    (M*) metrics override base ones -- same semantics as the JS reference's m()."""
    value = selected.get(metric, "X")
    if metric == "E" and value == "X":
        return "A"
    if metric in ("CR", "IR", "AR") and value == "X":
        return "H"
    modified_key = "M" + metric
    if modified_key in selected and selected[modified_key] != "X":
        return selected[modified_key]
    return value


def _macro_vector(selected: dict) -> str:
    av, pr, ui = _m(selected, "AV"), _m(selected, "PR"), _m(selected, "UI")
    if av == "N" and pr == "N" and ui == "N":
        eq1 = "0"
    elif (av == "N" or pr == "N" or ui == "N") and not (av == "N" and pr == "N" and ui == "N") and av != "P":
        eq1 = "1"
    else:
        eq1 = "2"

    ac, at = _m(selected, "AC"), _m(selected, "AT")
    eq2 = "0" if (ac == "L" and at == "N") else "1"

    vc, vi, va = _m(selected, "VC"), _m(selected, "VI"), _m(selected, "VA")
    if vc == "H" and vi == "H":
        eq3 = 0
    elif not (vc == "H" and vi == "H") and (vc == "H" or vi == "H" or va == "H"):
        eq3 = 1
    else:
        eq3 = 2

    msi, msa = _m(selected, "MSI"), _m(selected, "MSA")
    sc, si, sa = _m(selected, "SC"), _m(selected, "SI"), _m(selected, "SA")
    if msi == "S" or msa == "S":
        eq4 = 2 if False else 0  # kept structurally identical to the reference's branching
    elif not (msi == "S" or msa == "S") and (sc == "H" or si == "H" or sa == "H"):
        eq4 = 1
    else:
        eq4 = 2

    e = _m(selected, "E")
    eq5 = {"A": 0, "P": 1, "U": 2}[e]

    cr, ir, ar = _m(selected, "CR"), _m(selected, "IR"), _m(selected, "AR")
    if (cr == "H" and vc == "H") or (ir == "H" and vi == "H") or (ar == "H" and va == "H"):
        eq6 = 0
    else:
        eq6 = 1

    return f"{eq1}{eq2}{eq3}{eq4}{eq5}{eq6}"


def _extract_value_metric(metric: str, max_vector: str) -> str:
    idx = max_vector.index(metric)
    rest = max_vector[idx + len(metric) + 1:]
    end = rest.find("/")
    return rest[:end] if end > 0 else rest


def _get_eq_maxes(macro: str, eq: int):
    return _MAX_COMPOSED[f"eq{eq}"][macro[eq - 1]]


def cvss40_score(selected: dict) -> float:
    # shortcut: no impact anywhere -> 0
    if all(_m(selected, metric) == "N" for metric in ("VC", "VI", "VA", "SC", "SI", "SA")):
        return 0.0

    macro = _macro_vector(selected)
    value = _LOOKUP[macro]
    eq1, eq2, eq3, eq4, eq5, eq6 = (int(c) for c in macro)

    eq1_lower = f"{eq1 + 1}{eq2}{eq3}{eq4}{eq5}{eq6}"
    eq2_lower = f"{eq1}{eq2 + 1}{eq3}{eq4}{eq5}{eq6}"
    eq4_lower = f"{eq1}{eq2}{eq3}{eq4 + 1}{eq5}{eq6}"
    eq5_lower = f"{eq1}{eq2}{eq3}{eq4}{eq5 + 1}{eq6}"

    eq3eq6_left = eq3eq6_right = None
    if eq3 == 1 and eq6 == 1:
        eq3eq6_lower = f"{eq1}{eq2}{eq3 + 1}{eq4}{eq5}{eq6}"
    elif eq3 == 0 and eq6 == 1:
        eq3eq6_lower = f"{eq1}{eq2}{eq3 + 1}{eq4}{eq5}{eq6}"
    elif eq3 == 1 and eq6 == 0:
        eq3eq6_lower = f"{eq1}{eq2}{eq3}{eq4}{eq5}{eq6 + 1}"
    elif eq3 == 0 and eq6 == 0:
        eq3eq6_left = f"{eq1}{eq2}{eq3}{eq4}{eq5}{eq6 + 1}"
        eq3eq6_right = f"{eq1}{eq2}{eq3 + 1}{eq4}{eq5}{eq6}"
        eq3eq6_lower = None
    else:
        eq3eq6_lower = f"{eq1}{eq2}{eq3 + 1}{eq4}{eq5}{eq6 + 1}"

    score_eq1_lower = _LOOKUP.get(eq1_lower)
    score_eq2_lower = _LOOKUP.get(eq2_lower)
    score_eq4_lower = _LOOKUP.get(eq4_lower)
    score_eq5_lower = _LOOKUP.get(eq5_lower)
    if eq3 == 0 and eq6 == 0:
        left = _LOOKUP.get(eq3eq6_left)
        right = _LOOKUP.get(eq3eq6_right)
        if left is None:
            score_eq3eq6_lower = right
        elif right is None:
            score_eq3eq6_lower = left
        else:
            score_eq3eq6_lower = max(left, right)
    else:
        score_eq3eq6_lower = _LOOKUP.get(eq3eq6_lower)

    eq1_maxes = _get_eq_maxes(macro, 1)
    eq2_maxes = _get_eq_maxes(macro, 2)
    eq3_eq6_maxes = _MAX_COMPOSED["eq3"][str(eq3)][str(eq6)]
    eq4_maxes = _get_eq_maxes(macro, 4)
    eq5_maxes = _MAX_COMPOSED["eq5"][str(eq5)]

    max_vectors = [
        a + b + c + d + e
        for a in eq1_maxes for b in eq2_maxes for c in eq3_eq6_maxes for d in eq4_maxes for e in eq5_maxes
    ]

    distances = None
    for max_vector in max_vectors:
        d = {}
        ok = True
        for metric, levels in _LEVELS_BY_METRIC.items():
            sel_val = _m(selected, metric)
            max_val = _extract_value_metric(metric, max_vector) if metric in max_vector else None
            if max_val is None:
                continue
            dist = levels[sel_val] - levels[max_val]
            if dist < 0:
                ok = False
                break
            d[metric] = dist
        if ok:
            distances = d
            break
    if distances is None:
        distances = {}

    def total(*keys):
        return sum(distances.get(k, 0.0) for k in keys)

    sev_eq1 = total("AV", "PR", "UI")
    sev_eq2 = total("AC", "AT")
    sev_eq3eq6 = total("VC", "VI", "VA", "CR", "IR", "AR")
    sev_eq4 = total("SC", "SI", "SA")

    step = 0.1
    max_sev_eq1 = _MAX_SEVERITY["eq1"][str(eq1)] * step
    max_sev_eq2 = _MAX_SEVERITY["eq2"][str(eq2)] * step
    max_sev_eq3eq6 = _MAX_SEVERITY["eq3eq6"][str(eq3)][str(eq6)] * step
    max_sev_eq4 = _MAX_SEVERITY["eq4"][str(eq4)] * step

    n_existing_lower = 0
    normalized = []

    def contribute(score_lower, severity_distance, max_sev):
        nonlocal n_existing_lower
        if score_lower is None:
            return 0.0
        n_existing_lower += 1
        available = value - score_lower
        pct = severity_distance / max_sev if max_sev else 0.0
        return available * pct

    normalized.append(contribute(score_eq1_lower, sev_eq1, max_sev_eq1))
    normalized.append(contribute(score_eq2_lower, sev_eq2, max_sev_eq2))
    normalized.append(contribute(score_eq3eq6_lower, sev_eq3eq6, max_sev_eq3eq6))
    normalized.append(contribute(score_eq4_lower, sev_eq4, max_sev_eq4))
    if score_eq5_lower is not None:  # eq5's percent-to-next is always 0 per the reference
        n_existing_lower += 1
        normalized.append(0.0)

    mean_distance = sum(normalized) / n_existing_lower if n_existing_lower else 0.0
    final = value - mean_distance
    final = max(0.0, min(10.0, final))
    return round(final * 10) / 10


def score_and_band(vector: str):
    """vector may or may not include the leading 'CVSS:3.1/' / 'CVSS:4.0/' prefix."""
    metrics = parse_vector(vector)
    if vector.startswith("CVSS:4.0") or "VC" in metrics:
        score = cvss40_score(metrics)
    else:
        score = cvss31_score(metrics)
    return score, score_to_band(score)
