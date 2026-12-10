# Donations export: 2021–2025 (complete years)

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
