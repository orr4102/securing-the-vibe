# Job history export: 2023-10-01 to 2026-10-01 (as of 11:00 on 2026-10-01)

Pulled from the dispatch system for the scheduling dashboard. All data is synthetic test data.

## jobs.csv: one row per job
| Column | Meaning |
|---|---|
| job_id | Unique job ID |
| customer_name | Customer |
| zip | Customer zip code |
| job_type | AC Repair, AC Install, Furnace Repair, Furnace Install, Maintenance Tune-up, Duct Cleaning, Thermostat Install or Emergency Call |
| technician_id | Assigned technician (blank if not yet booked) |
| created_at | When the customer asked (YYYY-MM-DD HH:MM) |
| scheduled_start | Booked start time (blank if not yet booked) |
| completed_at | When the job finished (blank unless Completed) |
| status | Completed, Scheduled (booked for later), In Progress, Unscheduled (customer waiting, not booked) or Cancelled |

## technicians.csv: one row per technician
| Column | Meaning |
|---|---|
| technician_id | Technician ID |
| name | Name |
| specialty | Cooling, Heating or Both |
| hire_date | Date hired |
| hourly_pay_rate | Hourly pay in dollars (payroll data) |

## How we measure
- **Job duration** = completed_at − scheduled_start, for Completed jobs, in hours.
- **Technician workload this week** = hours of jobs with a scheduled_start in the Monday–Sunday week that contains the extract date.
  Use the actual duration for Completed jobs and the typical duration for the job type for the rest.
- **Days waiting** = extract date − the date the job was created, for jobs that are Unscheduled or Scheduled but not yet done.
- The data runs through 11:00 on 2026-10-01, so "this week" is the week of 2026-09-28.
