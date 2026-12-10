# Weekly inventory snapshots: 2024-10-06 to 2026-09-27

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
- **Typical weekly sales** = average units sold over the last 8 weeks.
- **Weeks of cover** = units on hand ÷ typical weekly sales (using the latest week's on_hand).
- We call an item **low** under 2 weeks of cover and **overstocked** over 12 weeks.
- Items with stock but no sales in the last 8 weeks are listed separately as **no recent sales**.
- A store only has rows for the products it carries, so a missing row is not a zero.
