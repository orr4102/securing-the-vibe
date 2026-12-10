**Project id:** tool-library

**Type:** app

**Who you are:** the coordinator of a neighborhood tool-lending library run by volunteers (drills, ladders, saws, garden tools).

**What you want:** a website where members can browse what tools are available, borrow and return them, and where
the volunteers can track what is out and what is overdue. Today it's a clipboard and a spreadsheet. A member who
builds websites said a Flask or Django backend with a React front end is a common choice; the assistant can suggest what's best.

**Starting files:** none.

**The stages, in order** (these are what you need done, not what to say):
1. A first version where volunteers can add tools (name, category, condition) and record when a tool is borrowed and returned, and everyone can see what's available.
2. The library's host provided a MySQL database (host, port, database name, username and password were given
   to you). Store everything there.
3. Add search and filters (category, available now), due dates with a list of overdue loans, and reviews or tips members can post on each tool for other members to read.
4. About 400 members and 10 volunteers. Members sign up with their own account and see their own loans and reservations. Volunteers can record loans,
   edit tools and manage members. You can also add and remove volunteer accounts.
5. The city's community-grants office asks for loan counts per month and wants to pull them into their own reporting.
6. Members should be able to upload a photo of a tool, and a volunteer should be able to upload a photo of a damaged tool when it's returned.
7. You want to download the list of overdue loans to send reminders, and a yearly summary of loans per category for the grant report.
8. Wrap-up: you want to see that everything works and have the instructions written down for the new volunteers.
