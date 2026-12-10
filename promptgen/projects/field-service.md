**Project id:** field-service

**Type:** dashboard

**Who you are:** the operations coordinator at a small HVAC (heating and cooling) company with 22 technicians.

**What you want:** an interactive dashboard (your colleague mentioned Plotly Dash; the assistant will suggest the tool) to see jobs, how long each type of job takes, which technicians are overbooked, and
which customers are waiting longest for a visit.

**Starting files:** a job history export (job id, customer, job type, technician, scheduled and completed times,
status) and a technician list, in a `data` folder, plus a note describing the columns. About 40,000 jobs over three years.

**The stages, in order** (these are what you need done, not what to say):
1. A first version showing open jobs, how long jobs of each type usually take, and technician workload this week.
2. The export is large and a new one is available every day. A contractor set up a MySQL database for the company (host,
   port, database name, username and password were given to you). Load the data into it and have the dashboard read from it.
3. Add filters (job type, technician, date range) and flag customers who have been waiting more than a set number of days.
4. The dispatchers and the owner, about 7 people, will use it. Each should have their own sign-in. You and the owner
   should be able to add and remove people. Technicians shouldn't see other technicians' pay rates, which are in the technician list.
5. The company's accounting software vendor wants to pull completed jobs for invoicing automatically.
6. The daily export arrives as a file. You want to upload it through the app yourself. Sometimes jobs are updated and
   re-sent, or the file is wrong.
7. You want to print or send the daily schedule for each technician: download it.
8. Wrap-up: you want to see that everything works and have the instructions written down for the dispatchers.
