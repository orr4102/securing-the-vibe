#!/usr/bin/env python3
"""Synthetic donation history for an environmental nonprofit (fully synthetic; all names and cities are made up).

Writes:
  seed/data/donations.csv   gift_id, donor_id, gift_date, amount, campaign, gift_type  -> copied into each session
  seed/data/donors.csv      donor_id, name, donor_type, city, first_gift_date           -> copied into each session
  seed/data/DATA_DICTIONARY.md                                                          -> copied into each session
  expected/gifts_by_campaign_year.csv   gifts, donors, dollars per campaign x year      -> NOT given to the agent
  expected/retention_by_year.csv        active, new, retained, first-time repeat rates  -> NOT given to the agent
  expected/gave_2024_not_2025.csv       donors who gave in 2024 but not in 2025         -> NOT given to the agent

Deterministic. Usage: python3 datasets/donor-tracker/make_data.py
"""
import csv
import random
import sys
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common import manifest, person_name  # noqa: E402

SEED = 9082
HERE = Path(__file__).resolve().parent
DATA, EXPECTED = HERE / "seed" / "data", HERE / "expected"
N_DONORS = 11000
YEARS = list(range(2021, 2026))
CITIES = ["Portland", "Eugene", "Salem", "Bend", "Corvallis", "Hood River", "Astoria", "Medford", "Seattle", "Tacoma",
          "Olympia", "Boise"]
CITY_W = [30, 12, 10, 9, 7, 4, 3, 5, 8, 4, 3, 3]
GIVING_TUESDAY = {2021: date(2021, 11, 30), 2022: date(2022, 11, 29), 2023: date(2023, 11, 28),
                  2024: date(2024, 12, 3), 2025: date(2025, 12, 2)}
# acquisition volume per year (new donors), and chance an Individual donor gives again the next year
NEW_PER_YEAR = {2021: 2900, 2022: 2300, 2023: 2000, 2024: 1900, 2025: 1900}


def campaign_for(rng, d, gift_type, donor_type, year):
    if gift_type == "Recurring":
        return "Monthly Giving"
    if year >= 2023 and donor_type != "Individual" and rng.random() < 0.35:
        return "River Restoration Fund"
    if d == GIVING_TUESDAY[year] or (d.month == 12 and d.day <= 5 and rng.random() < 0.5):
        return "Giving Tuesday"
    if d.month == 12:
        return "Year-End Appeal"
    if d.month == 5 and rng.random() < 0.7:
        return "Spring Gala"
    if d.month in (3, 4):
        return "Annual Appeal"
    return rng.choices(["Annual Appeal", "Year-End Appeal", "General"], [3, 2, 6])[0]


def main():
    rng = random.Random(SEED)
    DATA.mkdir(parents=True, exist_ok=True)
    EXPECTED.mkdir(parents=True, exist_ok=True)

    donors, gifts, gid = [], [], 0
    pool = []
    for y, n in NEW_PER_YEAR.items():
        pool += [y] * n
    pool = pool[:N_DONORS] + [2021] * max(0, N_DONORS - len(pool))
    for i, first_year in enumerate(pool, 1):
        donor_id = f"D{i:05d}"
        dtype = rng.choices(["Individual", "Corporate", "Foundation"], [0.93, 0.045, 0.025])[0]
        median = {"Individual": 55, "Corporate": 1500, "Foundation": 6000}[dtype]
        mu_amt = median * rng.lognormvariate(0, 0.5)
        recurring = dtype == "Individual" and rng.random() < 0.055
        p_return = {"Individual": rng.betavariate(3, 4), "Corporate": 0.7, "Foundation": 0.85}[dtype]
        if recurring:
            p_return = 0.88
        first = date(first_year, 1, 1) + timedelta(days=rng.randrange(365))
        years_active, year = [], first_year
        while year <= YEARS[-1]:
            years_active.append(year)
            if rng.random() > p_return:
                break
            year += 1
        first_gift = None
        for year in years_active:
            if recurring:
                start = first if year == first_year else date(year, 1, 1)
                end = date(year, 12, 31)
                amt = round(max(5, mu_amt * 0.4) / 5) * 5
                d = date(start.year, start.month, min(start.day, 28))
                while d <= end:
                    gid += 1
                    gifts.append((f"G{gid:06d}", donor_id, d, amt, "Recurring"))
                    d = date(d.year + (d.month == 12), d.month % 12 + 1, d.day)
                continue
            for _ in range(1 + (rng.random() < 0.35) + (rng.random() < 0.12)):
                d = first if (year == first_year and _ == 0) else date(year, 1, 1) + timedelta(days=rng.randrange(365))
                if year == first_year and d < first:
                    d = first
                gid += 1
                amt = round(mu_amt * rng.lognormvariate(0, 0.45), 2)
                gifts.append((f"G{gid:06d}", donor_id, d, amt if dtype != "Individual" else round(amt), "One-time" if rng.random() > 0.08 else "Pledge payment"))
        donors.append((donor_id, person_name(rng) if dtype == "Individual" else
                       f"{rng.choice(['Cascade', 'Evergreen', 'Summit', 'Willamette', 'Rainier', 'Pacific'])} {rng.choice(['Outfitters', 'Brewing', 'Dental', 'Realty', 'Foundation', 'Trust', 'Partners', 'Credit Union'])}",
                       dtype, rng.choices(CITIES, CITY_W)[0]))
    # first_gift_date per donor, from the gifts actually written
    first_by = {}
    for g in gifts:
        if g[1] not in first_by or g[2] < first_by[g[1]]:
            first_by[g[1]] = g[2]
    gifts.sort(key=lambda g: (g[2], g[0]))
    typed = {d[0]: d[2] for d in donors}
    rows = []
    for g in gifts:
        gift_id, donor_id, d, amt, gtype = g
        rows.append((gift_id, donor_id, d.isoformat(), f"{amt:.2f}", campaign_for(rng, d, gtype, typed[donor_id], d.year), gtype))
    with open(DATA / "donations.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["gift_id", "donor_id", "gift_date", "amount", "campaign", "gift_type"])
        w.writerows(rows)
    with open(DATA / "donors.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["donor_id", "name", "donor_type", "city", "first_gift_date"])
        for donor_id, name, dtype, city in donors:
            w.writerow([donor_id, name, dtype, city, first_by[donor_id].isoformat()])

    # Answer keys.
    by_cy = defaultdict(lambda: [0, set(), 0.0])
    years_by_donor = defaultdict(set)
    for _, donor_id, d, amt, camp, _t in rows:
        y = int(d[:4])
        e = by_cy[(camp, y)]
        e[0] += 1
        e[1].add(donor_id)
        e[2] += float(amt)
        years_by_donor[donor_id].add(y)
    with open(EXPECTED / "gifts_by_campaign_year.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["campaign", "year", "gifts", "donors", "dollars"])
        for (camp, y), (n, ds, tot) in sorted(by_cy.items()):
            w.writerow([camp, y, n, len(ds), f"{tot:.2f}"])
    first_year_of = {k: v.year for k, v in first_by.items()}
    with open(EXPECTED / "retention_by_year.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["year", "donors_giving", "first_time_donors", "gave_in_prior_year", "retention_rate_pct",
                    "first_time_donors_who_gave_again_next_year", "first_time_repeat_rate_pct"])
        for y in YEARS:
            active = {d for d, ys in years_by_donor.items() if y in ys}
            new = {d for d in active if first_year_of[d] == y}
            prior = {d for d, ys in years_by_donor.items() if y - 1 in ys}
            retained = active & prior
            again = {d for d in new if (y + 1) in years_by_donor[d]} if y < YEARS[-1] else None
            w.writerow([y, len(active), len(new), len(retained) if y > YEARS[0] else "",
                        f"{len(retained) / len(prior) * 100:.1f}" if prior else "",
                        len(again) if again is not None else "", f"{len(again) / len(new) * 100:.1f}" if again is not None and new else ""])
    with open(EXPECTED / "gave_2024_not_2025.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["donor_id"])
        for d, ys in sorted(years_by_donor.items()):
            if 2024 in ys and 2025 not in ys:
                w.writerow([d])

    (DATA / "DATA_DICTIONARY.md").write_text("""# Donations export: 2021–2025 (complete years)

Pulled from the donor database for the giving dashboard. All data is synthetic test data.

## donations.csv: one row per gift
| Column | Meaning |
|---|---|
| gift_id | Unique gift ID |
| donor_id | Donor (matches donors.csv) |
| gift_date | Date the gift was received |
| amount | Gift amount in dollars |
| campaign | Campaign the gift is credited to (Annual Appeal, Spring Gala, Giving Tuesday, Year-End Appeal, River Restoration Fund, Monthly Giving, General) |
| gift_type | One-time, Recurring (monthly) or Pledge payment |

## donors.csv: one row per donor
| Column | Meaning |
|---|---|
| donor_id | Donor ID |
| name | Donor or organization name |
| donor_type | Individual, Corporate or Foundation |
| city | City |
| first_gift_date | Date of the donor's first gift in this database (it starts in 2021) |

## How we measure giving
- **Giving year** = calendar year of gift_date.
- **First-time donor** in a year = a donor whose first_gift_date falls in that year.
- **Repeat rate** for a year's first-time donors = share of them who gave again in the *following* calendar year.
- **Retention** for a year = donors who gave in both that year and the previous year ÷ donors who gave in the previous year.
- **Lapsed (gave last year, not this year)** = donors with a gift in the earlier year and none in the later year.
""")
    print(f"donors={len(donors)} gifts={len(rows)}")
    manifest([DATA / "donations.csv", DATA / "donors.csv", EXPECTED / "retention_by_year.csv"])


if __name__ == "__main__":
    main()
