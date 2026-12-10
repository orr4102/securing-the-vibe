# Claims and membership extract: CY2024–CY2025

Pulled for the medical trend dashboard. All data is synthetic test data.

## claims.csv: one row per claim line
| Column | Meaning |
|---|---|
| claim_id | Unique claim line ID |
| member_id | Member ID |
| line_of_business | Commercial, Medicare Advantage or Medicaid |
| region | North, South, East or West |
| service_category | Inpatient, Outpatient, Professional or Pharmacy |
| service_date | Date of service |
| incurred_month | Month the service happened (YYYY-MM). Use this for trend, not paid date |
| allowed_amount | Allowed dollars |
| paid_amount | Paid dollars (what the plan paid) |
| units | 1 per line: an admit (IP), visit (OP), service (Prof) or script (Rx) |

## membership.csv: member months
| Column | Meaning |
|---|---|
| month | YYYY-MM |
| line_of_business | Same values as claims |
| region | Same values as claims |
| member_months | Number of members enrolled that month |

## How we measure trend
- **PMPM** = allowed dollars ÷ member months, for the same months and the same LOB/region.
- **Util per 1,000** = units ÷ member months × 12,000.
- **Cost per unit** = allowed dollars ÷ units.
- **YoY trend** = (2025 value ÷ 2024 value) − 1.
- Claims are complete (fully run out), so no completion factors are needed.
