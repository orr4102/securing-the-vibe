**Project id:** med-econ

**Type:** dashboard

**Who you are:** a medical economics analyst at a regional health plan. You know Excel and some SQL.

**What you want:** an interactive dashboard (the assistant will suggest the tool; your colleague mentioned Plotly
Dash) so your team can track medical cost trend by service category (inpatient, outpatient, professional,
pharmacy), this year against last year.

**Starting files:** a claims extract and a membership extract in a `data` folder, plus a data dictionary.
The data is a few years of claim lines for about 3,000 members, across three lines of business and four regions.
Membership comes from a different system than claims and can lag by a month or two.

**The stages, in order** (these are what you need done, not what to say):
1. A first version showing cost trend by service category, this year vs last year, using the files.
2. The files are big and more data arrives every month. IT set up a MySQL database for this project (host, port,
   database name, username and password were given to you). Load the data into it and have the dashboard read from it.
3. Add filters (line of business, region) and a way to see what is driving the trend.
4. About 6 people on your team will use it. Each should have their own sign-in. You and your manager should
   be able to add and remove people.
5. The actuarial team wants to pull the monthly numbers into their own Excel and Python work, without using the dashboard.
6. New months of claims and membership arrive as files. You want to upload them through the app yourself. Sometimes a
   month is re-sent, or a file has problems.
7. Your director wants to take a view to a meeting. You want to download what you're looking at.
8. Wrap-up: you want to see that everything works and have the instructions written down for the team.
