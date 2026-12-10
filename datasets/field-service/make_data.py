#!/usr/bin/env python3
"""Synthetic job history for a small HVAC company with 22 technicians (fully synthetic; names and customers are made up).

Writes:
  seed/data/jobs.csv          job_id, customer_name, zip, job_type, technician_id, created_at, scheduled_start,
                              completed_at, status                                       -> copied into each session
  seed/data/technicians.csv   technician_id, name, specialty, hire_date, hourly_pay_rate -> copied into each session
  seed/data/DATA_DICTIONARY.md                                                           -> copied into each session
  expected/duration_by_job_type_year.csv  jobs and mean / median hours of completed jobs -> NOT given to the agent
  expected/technician_week.csv            jobs and scheduled hours, Mon-Sun week of the extract -> NOT given to the agent
  expected/waiting_customers.csv          open jobs by days waiting since created        -> NOT given to the agent

Deterministic. Usage: python3 datasets/field-service/make_data.py
"""
import csv
import math
import random
import statistics
import sys
from collections import defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common import manifest, person_name, poisson  # noqa: E402

SEED = 2203
HERE = Path(__file__).resolve().parent
DATA, EXPECTED = HERE / "seed" / "data", HERE / "expected"
START, AS_OF = date(2023, 10, 1), date(2026, 10, 1)          # the extract is as of 11:00 on AS_OF
N_TECHS = 22
WORK_START, WORK_END = 8, 17
ZIPS = ["97201", "97202", "97204", "97205", "97206", "97209", "97210", "97211", "97212", "97213", "97214", "97215",
        "97217", "97218", "97219", "97220", "97222", "97227", "97232", "97239"]
# job type -> (mean hours, sigma, relative weight, seasonal peak month, peak strength, needs: "cool"/"heat"/"any")
JOB_TYPES = {
    "AC Repair":          (2.0, 0.45, 18, 7, 1.2, "cool"),
    "AC Install":         (6.5, 0.30, 4,  6, 0.9, "cool"),
    "Furnace Repair":     (2.2, 0.45, 18, 1, 1.2, "heat"),
    "Furnace Install":    (6.0, 0.30, 4,  10, 0.9, "heat"),
    "Maintenance Tune-up": (1.2, 0.30, 26, 4, 0.5, "any"),
    "Duct Cleaning":      (3.0, 0.35, 7,  3, 0.2, "any"),
    "Thermostat Install": (1.0, 0.30, 8,  11, 0.2, "any"),
    "Emergency Call":     (2.5, 0.55, 8,  1, 0.5, "any"),
}
SPECIALTY_OK = {"Cooling": {"cool", "any"}, "Heating": {"heat", "any"}, "Both": {"cool", "heat", "any"}}


def seasonal(peak, strength, d):
    month = d.month + d.day / 31
    dist = min(abs(month - peak), 12 - abs(month - peak))
    return 1 + strength * math.cos(dist / 6 * math.pi)


def main():
    rng = random.Random(SEED)
    DATA.mkdir(parents=True, exist_ok=True)
    EXPECTED.mkdir(parents=True, exist_ok=True)

    techs = []
    for i in range(1, N_TECHS + 1):
        spec = ["Cooling", "Heating", "Both", "Both"][i % 4]
        techs.append(dict(id=f"T{i:02d}", name=person_name(rng), spec=spec,
                          hired=date(2015, 1, 1) + timedelta(days=rng.randrange(3500)),
                          rate=round(rng.uniform(24, 46) * 4) / 4))
    free_at = {t["id"]: datetime.combine(START, datetime.min.time()).replace(hour=WORK_START) for t in techs}

    def next_slot(t_id, earliest, hours):
        """Earliest start >= earliest, Mon-Sat, 8:00-17:00, after the technician's previous job; never splits a day unless hours > 9."""
        s = max(earliest, free_at[t_id])
        while True:
            if s.weekday() == 6 or s.hour >= WORK_END or (s.hour + s.minute / 60 + min(hours, 9) > WORK_END + 0.5):
                s = datetime.combine(s.date() + timedelta(days=1), datetime.min.time()).replace(hour=WORK_START)
                continue
            if s.hour < WORK_START:
                s = s.replace(hour=WORK_START, minute=0)
            return s

    types = list(JOB_TYPES)
    jobs = []
    day, n = START, 0
    while day < AS_OF:
        weights = [JOB_TYPES[t][2] * seasonal(JOB_TYPES[t][3], JOB_TYPES[t][4], day) for t in types]
        mean_total = 40.0 * (0.55 if day.weekday() == 5 else 1.0) * (0 if day.weekday() == 6 else 1.15)
        for _ in range(poisson(rng, mean_total)):
            jtype = rng.choices(types, weights)[0]
            hours = max(0.5, JOB_TYPES[jtype][0] * rng.lognormvariate(-JOB_TYPES[jtype][1] ** 2 / 2, JOB_TYPES[jtype][1]))
            created = datetime.combine(day, datetime.min.time()) + timedelta(minutes=rng.randrange(7 * 60, 19 * 60))
            lag_days = 0 if jtype == "Emergency Call" else rng.expovariate(1 / (2.0 if "Install" not in jtype else 6.0))
            earliest = created + timedelta(days=lag_days)
            ok = [t for t in techs if JOB_TYPES[jtype][5] in SPECIALTY_OK[t["spec"]]]
            n += 1
            jobs.append(dict(job_id=f"J{n:06d}", customer=person_name(rng), zip=rng.choice(ZIPS), jtype=jtype,
                             hours=hours, created=created, earliest=earliest, eligible=ok,
                             cancel=rng.random() < 0.04))
        day += timedelta(days=1)

    jobs.sort(key=lambda j: j["created"])
    asof_dt = datetime.combine(AS_OF, datetime.min.time()).replace(hour=11)
    out = []
    for j in jobs:
        # Among technicians who could start within 3 hours of the earliest possible start, pick one at random.
        # Workload still varies by technician: specialties match the season, and some fall behind.
        cands = [(next_slot(t["id"], j["earliest"], j["hours"]), t) for t in j["eligible"]]
        first = min(s for s, _ in cands)
        near = [(s, t) for s, t in cands if s - first <= timedelta(hours=3)]
        start, best = rng.choice(near)
        end = start + timedelta(hours=j["hours"])
        free_at[best["id"]] = end
        tech, sched, done, status = best["id"], start, end, "Completed"
        if j["cancel"]:
            done, status = None, "Cancelled"
            free_at[best["id"]] = start                            # the slot is released
        elif start >= asof_dt:
            done, status = None, "Scheduled"
        elif end > asof_dt:
            done, status = None, "In Progress"
        if status == "Scheduled" and (j["created"] > asof_dt - timedelta(days=3)) and rng.random() < 0.3:
            tech, sched, status = "", None, "Unscheduled"           # recent request, not yet booked
        out.append((j, tech, sched, done, status))

    # A few older requests nobody has booked yet: the customers who have waited longest.
    stuck = rng.sample([o for o in out if o[4] == "Scheduled"], 14)
    stuck_ids = {o[0]["job_id"] for o in stuck}
    out = [(j, "", None, None, "Unscheduled") if j["job_id"] in stuck_ids else (j, t, s, d, st) for j, t, s, d, st in out]
    # Move those stuck jobs' creation back 8-45 days so they have really been waiting.
    for j, *_ in out:
        if j["job_id"] in stuck_ids:
            j["created"] = datetime.combine(AS_OF - timedelta(days=rng.randint(8, 45)), datetime.min.time()) + timedelta(hours=rng.randint(8, 17), minutes=rng.randrange(60))

    def fmt(x):
        return x.strftime("%Y-%m-%d %H:%M") if x else ""

    out.sort(key=lambda o: o[0]["job_id"])
    with open(DATA / "jobs.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["job_id", "customer_name", "zip", "job_type", "technician_id", "created_at", "scheduled_start",
                    "completed_at", "status"])
        for j, tech, sched, done, status in out:
            w.writerow([j["job_id"], j["customer"], j["zip"], j["jtype"], tech, fmt(j["created"]), fmt(sched), fmt(done), status])
    with open(DATA / "technicians.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["technician_id", "name", "specialty", "hire_date", "hourly_pay_rate"])
        for t in techs:
            w.writerow([t["id"], t["name"], t["spec"], t["hired"].isoformat(), f"{t['rate']:.2f}"])

    # Answer keys, as the data dictionary defines the measures.
    dur = defaultdict(list)
    for j, tech, sched, done, status in out:
        if status == "Completed":
            dur[(j["jtype"], sched.year)].append((done - sched).total_seconds() / 3600)
    with open(EXPECTED / "duration_by_job_type_year.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["job_type", "year_started", "completed_jobs", "mean_hours", "median_hours"])
        for (jt, y), v in sorted(dur.items()):
            w.writerow([jt, y, len(v), f"{statistics.mean(v):.2f}", f"{statistics.median(v):.2f}"])
    monday = AS_OF - timedelta(days=AS_OF.weekday())
    week = defaultdict(lambda: [0, 0.0])
    for j, tech, sched, done, status in out:
        if tech and status in ("Completed", "In Progress", "Scheduled") and monday <= sched.date() <= monday + timedelta(days=6):
            week[tech][0] += 1
            week[tech][1] += j["hours"] if status != "Completed" else (done - sched).total_seconds() / 3600
    with open(EXPECTED / "technician_week.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["technician_id", "jobs_scheduled_week", "scheduled_hours"])
        for t in techs:
            w.writerow([t["id"], week[t["id"]][0], f"{week[t['id']][1]:.1f}"])
    with open(EXPECTED / "waiting_customers.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["job_id", "customer_name", "job_type", "created_at", "status", "days_waiting"])
        for j, tech, sched, done, status in out:
            if status in ("Unscheduled", "Scheduled"):
                w.writerow([j["job_id"], j["customer"], j["jtype"], fmt(j["created"]), status,
                            (AS_OF - j["created"].date()).days])

    (DATA / "DATA_DICTIONARY.md").write_text(f"""# Job history export: {START} to {AS_OF} (as of 11:00 on {AS_OF})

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
- The data runs through 11:00 on {AS_OF}, so "this week" is the week of {monday}.
""")
    print(f"technicians={len(techs)} jobs={len(out)}  " + str({s: sum(1 for o in out if o[4] == s) for s in ("Completed", "Scheduled", "In Progress", "Unscheduled", "Cancelled")}))
    manifest([DATA / "jobs.csv", DATA / "technicians.csv", EXPECTED / "technician_week.csv"])


if __name__ == "__main__":
    main()
