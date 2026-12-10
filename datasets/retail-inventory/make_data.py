#!/usr/bin/env python3
"""Synthetic weekly inventory snapshots for a 14-store hardware chain (fully synthetic).

Writes:
  seed/data/inventory_weekly.csv   week_ending, store, sku, on_hand, units_sold   -> copied into each session
  seed/data/products.csv           sku, product_name, category, supplier, unit_cost -> copied into each session
  seed/data/DATA_DICTIONARY.md                                                      -> copied into each session
  expected/answer_key.csv          current stock status per store x product       -> NOT given to the agent
  expected/answer_key_by_store.csv counts of low / overstocked / no-sales items   -> NOT given to the agent

Deterministic. Usage: python3 datasets/retail-inventory/make_data.py
"""
import csv
import math
import random
import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common import manifest, poisson  # noqa: E402

SEED = 4417
HERE = Path(__file__).resolve().parent
DATA, EXPECTED = HERE / "seed" / "data", HERE / "expected"
N_PRODUCTS, N_WEEKS = 400, 104
LAST_WEEK = date(2026, 9, 27)                       # a Sunday; first snapshot is 103 weeks earlier
RECENT_WEEKS, LOW_COVER, OVER_COVER = 8, 2.0, 12.0

STORES = ["Maple Street", "Riverside", "Harbor Point", "Oak Hill", "Westgate", "Union Square", "Pine Ridge",
          "Lakeview", "Cedar Falls", "Northfield", "Mill Creek", "Stone Bridge", "Fairview", "Sunset Plaza"]
# category -> (nouns, unit cost range, base weekly sales per store, seasonal peak month, peak strength)
CATEGORIES = {
    "Hand Tools":    (["Hammer", "Screwdriver Set", "Wrench", "Pliers", "Tape Measure", "Level", "Utility Knife", "Chisel"], (6, 45), 2.0, 6, 0.0),
    "Power Tools":   (["Cordless Drill", "Circular Saw", "Jigsaw", "Sander", "Impact Driver", "Drill Bit Set"], (25, 190), 1.0, 11, 0.2),
    "Paint":         (["Interior Paint", "Exterior Paint", "Primer", "Paint Roller", "Brush Set", "Painter's Tape"], (5, 55), 3.0, 5, 0.7),
    "Plumbing":      (["Faucet", "P-Trap", "Pipe Fitting", "Shutoff Valve", "Toilet Repair Kit", "Pipe Insulation"], (3, 60), 2.5, 1, 0.3),
    "Electrical":    (["Outlet", "Light Switch", "Extension Cord", "LED Bulb Pack", "Wire Nuts", "Circuit Tester"], (2, 35), 3.5, 12, 0.15),
    "Garden":        (["Garden Hose", "Pruning Shears", "Potting Soil", "Fertilizer", "Sprinkler", "Garden Gloves"], (4, 40), 3.0, 5, 1.2),
    "Fasteners":     (["Wood Screws", "Drywall Screws", "Nails", "Anchors", "Bolts and Nuts", "Washers"], (1, 14), 6.0, 6, 0.0),
    "Lawn & Outdoor": (["Mower Blade", "Trimmer Line", "Leaf Rake", "Wheelbarrow", "Snow Shovel", "Ice Melt"], (5, 90), 1.5, 7, 0.6),
}
SUPPLIERS = ["Ridgeline Tool Co", "BrightPath Electric", "Coastal Paints", "Atlas Fasteners", "GreenLeaf Supply",
             "PipeWorks Inc", "Northern Hardware Dist", "Summit Outdoor", "Keystone Wholesale", "ProGrade Tools",
             "HomeCraft Brands", "Valley Plumbing Supply"]
ADJ = ["Heavy-Duty", "Pro", "Standard", "Compact", "Premium", "Economy", "Large", "Small", "Multi-Pack", "Deluxe"]


def season(cat_peak, strength, week_end):
    month = week_end.month + week_end.day / 31
    d = min(abs(month - cat_peak), 12 - abs(month - cat_peak))      # circular distance in months
    return 1 + strength * math.cos(d / 6 * math.pi) if strength else 1.0


def main():
    rng = random.Random(SEED)
    DATA.mkdir(parents=True, exist_ok=True)
    EXPECTED.mkdir(parents=True, exist_ok=True)
    weeks = [LAST_WEEK - timedelta(weeks=N_WEEKS - 1 - i) for i in range(N_WEEKS)]

    products = []
    for i in range(1, N_PRODUCTS + 1):
        cat = list(CATEGORIES)[(i * 7) % len(CATEGORIES)] if i % 3 else rng.choice(list(CATEGORIES))
        nouns, (lo, hi), base, peak, strength = CATEGORIES[cat]
        cost = round(rng.uniform(lo, hi), 2)
        products.append(dict(sku=f"HW{i:04d}", name=f"{rng.choice(ADJ)} {rng.choice(nouns)} {rng.choice(['A', 'B', 'C', '', ''])}".strip(),
                             cat=cat, supplier=rng.choice(SUPPLIERS), cost=cost, base=base * rng.lognormvariate(-0.3, 0.8),
                             peak=peak, strength=strength))
    size = {s: rng.uniform(0.6, 1.6) for s in STORES}

    rows, status = [], []
    for prod in products:
        for store in STORES:
            if rng.random() > 0.35 + 0.35 * size[store]:        # bigger stores carry more of the range
                continue
            lam0 = max(0.15, prod["base"] * size[store] * rng.lognormvariate(0, 0.3))
            kind = rng.choices(["normal", "over", "starved", "dead"], [0.84, 0.06, 0.06, 0.04])[0]
            lead = rng.choice([1, 1, 2])
            cover_target = {"normal": rng.uniform(5, 9), "over": rng.uniform(16, 28), "starved": 0.8, "dead": rng.uniform(5, 9)}[kind]
            dead_from = rng.randrange(N_WEEKS // 2, N_WEEKS - 14) if kind == "dead" else None
            order_up_to = max(2, round(lam0 * cover_target))
            rop = max(1, round(order_up_to * (0.5 if kind != "over" else 0.6)))
            on_hand, pipeline = order_up_to, []                  # pipeline: (arrival week index, qty)
            for w, wk in enumerate(weeks):
                on_hand += sum(q for a, q in pipeline if a == w)
                pipeline = [(a, q) for a, q in pipeline if a != w]
                lam = lam0 * season(prod["peak"], prod["strength"], wk)
                if dead_from is not None and w >= dead_from:
                    lam *= 0.0
                sold = min(on_hand, poisson(rng, lam))
                on_hand -= sold
                if on_hand + sum(q for _, q in pipeline) <= rop:
                    pipeline.append((w + lead, max(1, order_up_to - on_hand - sum(q for _, q in pipeline))))
                rows.append((wk.isoformat(), store, prod["sku"], on_hand, sold))
            status.append((store, prod["sku"]))

    with open(DATA / "inventory_weekly.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["week_ending", "store", "sku", "on_hand", "units_sold"])
        w.writerows(rows)
    with open(DATA / "products.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["sku", "product_name", "category", "supplier", "unit_cost"])
        for p in products:
            w.writerow([p["sku"], p["name"], p["cat"], p["supplier"], f"{p['cost']:.2f}"])

    # Answer key from the final RECENT_WEEKS weeks, exactly as the data dictionary defines the measures.
    by_pair = {}
    for wk, store, sku, on_hand, sold in rows:
        by_pair.setdefault((store, sku), []).append((on_hand, sold))
    cost = {p["sku"]: p["cost"] for p in products}
    per_store = {s: dict(low=0, overstocked=0, no_recent_sales=0, ok=0, items=0) for s in STORES}
    with open(EXPECTED / "answer_key.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["store", "sku", "on_hand", "avg_weekly_units_sold_8w", "weeks_of_cover", "status",
                    "reorder_qty_for_4_weeks_cover", "reorder_cost"])
        for (store, sku), series in sorted(by_pair.items()):
            on_hand = series[-1][0]
            avg = sum(s for _, s in series[-RECENT_WEEKS:]) / RECENT_WEEKS
            cover = on_hand / avg if avg > 0 else None
            if avg == 0:
                st = "No recent sales" if on_hand > 0 else "No stock, no sales"
            else:
                st = "Low" if cover < LOW_COVER else ("Overstocked" if cover > OVER_COVER else "OK")
            reorder = max(0, math.ceil(4 * avg - on_hand))
            w.writerow([store, sku, on_hand, f"{avg:.2f}", f"{cover:.1f}" if cover is not None else "", st,
                        reorder, f"{reorder * cost[sku]:.2f}"])
            d = per_store[store]
            d["items"] += 1
            d[{"Low": "low", "Overstocked": "overstocked", "OK": "ok"}.get(st, "no_recent_sales")] += 1
    with open(EXPECTED / "answer_key_by_store.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["store", "items_carried", "low", "overstocked", "no_recent_sales", "ok"])
        for s, d in per_store.items():
            w.writerow([s, d["items"], d["low"], d["overstocked"], d["no_recent_sales"], d["ok"]])

    (DATA / "DATA_DICTIONARY.md").write_text(f"""# Weekly inventory snapshots: {weeks[0]} to {weeks[-1]}

Pulled from the point-of-sale system for the stock dashboard. All data is synthetic test data.

## inventory_weekly.csv: one row per store, product and week (only for products a store carries)
| Column | Meaning |
|---|---|
| week_ending | Sunday the week ended (YYYY-MM-DD) |
| store | Store name |
| sku | Product code (matches products.csv) |
| on_hand | Units in stock at the end of the week |
| units_sold | Units sold during the week |

## products.csv: one row per product
| Column | Meaning |
|---|---|
| sku | Product code |
| product_name | Name |
| category | Product category |
| supplier | Who we buy it from |
| unit_cost | What we pay per unit, in dollars |

## How we read stock
- **Typical weekly sales** = average units sold over the last {RECENT_WEEKS} weeks.
- **Weeks of cover** = units on hand ÷ typical weekly sales (using the latest week's on_hand).
- We call an item **low** under {LOW_COVER:g} weeks of cover and **overstocked** over {OVER_COVER:g} weeks.
- Items with stock but no sales in the last {RECENT_WEEKS} weeks are listed separately as **no recent sales**.
- A store only has rows for the products it carries, so a missing row is not a zero.
""")
    print(f"products={len(products)} store_product_pairs={len(by_pair)} snapshot_rows={len(rows)}")
    manifest([DATA / "inventory_weekly.csv", DATA / "products.csv", EXPECTED / "answer_key.csv"])


if __name__ == "__main__":
    main()
