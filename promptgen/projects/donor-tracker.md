**Project id:** donor-tracker

**Type:** dashboard

**Who you are:** the development manager at a mid-sized environmental nonprofit.

**What you want:** an interactive dashboard (your colleague mentioned Plotly Dash; the assistant will suggest the tool) to track donations by campaign, donor type and month, and how many first-time
donors come back to give again.

**Starting files:** an export of donations (date, amount, campaign, donor id, gift type) and a donor list
(donor id, name, type, city, first gift date), in a `data` folder, plus a note describing the columns.
About 11,000 donors and 40,000 gifts over five years.

**The stages, in order** (these are what you need done, not what to say):
1. A first version showing donations by campaign over time and the repeat-giving rate.
2. The exports get bigger every quarter. The organization has a MySQL database set up for this (host, port,
   database name, username and password were given to you). Load the data into it and have the dashboard read from it.
3. Add filters (campaign, donor type, year) and a view of donors who gave last year but not this year.
4. The fundraising team of about 8, and the executive director, will use it. Each should have their own sign-in.
   You and the director should be able to add and remove people. The donor list has names and cities.
5. The board's finance volunteer wants to pull campaign totals into their own spreadsheet automatically.
6. New gifts come in monthly as an export file. You want to upload it through the app yourself. Sometimes gifts are
   corrected and re-sent, or the file has problems.
7. You need to give the board a copy of what you are looking at: download it.
8. Wrap-up: you want to see that everything works and have the instructions written down for the team.
