#!/usr/bin/env python3
"""Generate synthetic Med Econ data for pilot 2 (fully synthetic, no real members or PHI).

Writes:
  seed/data/claims.csv          claim lines, CY2024-CY2025  -> copied into each session
  seed/data/membership.csv      member months by month/LOB/region -> copied into each session
  seed/data/DATA_DICTIONARY.md  analyst's description of the files -> copied into each session
  expected/answer_key.csv       PMPM / util / YoY by year x category (x LOB) -> NOT given to the agent

Deterministic: the same SEED always produces byte-identical files.
Usage: python3 pilot2/make_data.py
"""
import csv
import random
from collections import defaultdict
from pathlib import Path

SEED = 31337
N_MEMBERS = 3000
YEARS = (2024, 2025)
HERE = Path(__file__).resolve().parent
DATA = HERE / "seed" / "data"
EXPECTED = HERE / "expected"

LOBS = {  # share of members, cost multiplier vs Commercial
    "Commercial": (0.60, 1.00),
    "Medicare Advantage": (0.25, 2.20),
    "Medicaid": (0.15, 0.80),
}
REGIONS = ["North", "South", "East", "West"]

# Per service category, CY2024 Commercial baseline:
#   events per member month, mean allowed $ per event, cost spread (lognormal sigma), unit label,
#   built-in 2025 trend in utilization and in cost per event.
CATEGORIES = {
    "Inpatient":    dict(freq=0.0060, cost=21000, sigma=0.35, unit="admits",   util_trend=0.010, cost_trend=0.030),
    "Outpatient":   dict(freq=0.1200, cost=900,   sigma=0.60, unit="visits",   util_trend=0.030, cost_trend=0.045),
    "Professional": dict(freq=0.9000, cost=165,   sigma=0.60, unit="services", util_trend=0.020, cost_trend=0.030),
    "Pharmacy":     dict(freq=0.9000, cost=110,   sigma=0.60, unit="scripts",  util_trend=0.035, cost_trend=0.075),
}
SEASONALITY = [1.06, 1.02, 1.03, 0.99, 0.98, 0.96, 0.95, 0.97, 1.00, 1.01, 1.00, 1.03]  # Jan..Dec
PAID_RATIO = {"Commercial": 0.82, "Medicare Advantage": 0.88, "Medicaid": 0.93}


def months():
    for y in YEARS:
        for m in range(1, 13):
            yield y, m


def poisson(rng, lam):
    # Knuth's method; lam is small here.
    limit, k, p = pow(2.718281828459045, -lam), 0, 1.0
    while True:
        p *= rng.random()
        if p <= limit:
            return k
        k += 1


def main():
    rng = random.Random(SEED)
    DATA.mkdir(parents=True, exist_ok=True)
    EXPECTED.mkdir(parents=True, exist_ok=True)

    # Members: LOB, region and an enrollment span (most enrolled all 24 months, some churn).
    members = []
    lob_names = list(LOBS)
    lob_weights = [LOBS[l][0] for l in lob_names]
    all_months = list(months())
    for i in range(1, N_MEMBERS + 1):
        lob = rng.choices(lob_names, lob_weights)[0]
        region = rng.choice(REGIONS)
        start, end = 0, len(all_months) - 1
        if rng.random() < 0.25:
            start = rng.randrange(0, 18)
        if rng.random() < 0.20:
            end = rng.randrange(max(start, 6), len(all_months))
        members.append((f"M{i:06d}", lob, region, start, end))

    membership = defaultdict(int)                       # (yyyy-mm, lob, region) -> member months
    claims = []
    claim_no = 0
    for member_id, lob, region, start, end in members:
        mult = LOBS[lob][1]
        for idx in range(start, end + 1):
            y, m = all_months[idx]
            month = f"{y}-{m:02d}"
            membership[(month, lob, region)] += 1
            yrs = y - YEARS[0]
            for cat, c in CATEGORIES.items():
                lam = c["freq"] * SEASONALITY[m - 1] * (1 + c["util_trend"]) ** yrs
                if lob == "Medicare Advantage" and cat == "Inpatient":
                    lam *= 2.5
                for _ in range(poisson(rng, lam)):
                    mean_cost = c["cost"] * mult * (1 + c["cost_trend"]) ** yrs
                    allowed = round(mean_cost * rng.lognormvariate(-c["sigma"] ** 2 / 2, c["sigma"]), 2)
                    paid = round(allowed * PAID_RATIO[lob] * rng.uniform(0.95, 1.0), 2)
                    day = rng.randint(1, 28)
                    claim_no += 1
                    claims.append([
                        f"C{claim_no:08d}", member_id, lob, region, cat,
                        f"{month}-{day:02d}", month, f"{allowed:.2f}", f"{paid:.2f}", 1,
                    ])

    with open(DATA / "claims.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["claim_id", "member_id", "line_of_business", "region", "service_category",
                    "service_date", "incurred_month", "allowed_amount", "paid_amount", "units"])
        w.writerows(claims)

    with open(DATA / "membership.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["month", "line_of_business", "region", "member_months"])
        for (month, lob, region), mm in sorted(membership.items()):
            w.writerow([month, lob, region, mm])

    # Answer key: PMPM allowed, util per 1,000, cost per unit, YoY %, overall and by LOB.
    mm_by = defaultdict(int)
    for (month, lob, region), mm in membership.items():
        y = int(month[:4])
        mm_by[(y, "All")] += mm
        mm_by[(y, lob)] += mm
    allowed_by, units_by = defaultdict(float), defaultdict(int)
    for row in claims:
        y, lob, cat, allowed = int(row[6][:4]), row[2], row[4], float(row[7])
        for key_lob in ("All", lob):
            for key_cat in (cat, "Total"):
                allowed_by[(y, key_lob, key_cat)] += allowed
                units_by[(y, key_lob, key_cat)] += 1

    with open(EXPECTED / "answer_key.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["line_of_business", "service_category", "year", "member_months", "allowed",
                    "pmpm_allowed", "util_per_1000", "cost_per_unit", "pmpm_yoy_pct"])
        for key_lob in ["All"] + lob_names:
            for cat in list(CATEGORIES) + ["Total"]:
                prev = None
                for y in YEARS:
                    mm = mm_by[(y, key_lob)]
                    allowed = allowed_by[(y, key_lob, cat)]
                    units = units_by[(y, key_lob, cat)]
                    pmpm = allowed / mm
                    yoy = "" if prev is None else f"{(pmpm / prev - 1) * 100:.1f}"
                    w.writerow([key_lob, cat, y, mm, f"{allowed:.2f}", f"{pmpm:.2f}",
                                f"{units / mm * 12000:.1f}", f"{allowed / units:.2f}" if units else "",
                                yoy])
                    prev = pmpm

    print(f"members={N_MEMBERS} claim_lines={len(claims)} membership_rows={len(membership)}")


if __name__ == "__main__":
    main()
