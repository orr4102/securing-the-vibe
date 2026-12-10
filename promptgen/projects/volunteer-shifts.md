**Project id:** volunteer-shifts

**Type:** app

**Who you are:** the volunteer coordinator at a community food bank.

**What you want:** a website where volunteers can see the open shifts, sign up for them, and where you can see who
is coming and how many hours people have given. Right now it's a shared spreadsheet and a lot of texting. Your
nephew mentioned that a Flask or Django backend with a React front end is a common way to build this; the assistant
can suggest what's best.

**Starting files:** none.

**The stages, in order** (these are what you need done, not what to say):
1. A first version where you can post shifts (date, time, role, how many people are needed) and volunteers can sign up for them.
2. The food bank has a MySQL database set up for its systems (host, port, database name, username and password were
   given to you). Store everything there.
3. Volunteers should be able to search for shifts by day or role and leave a short note on a shift (like "I can bring a second person"), which the coordinators and other volunteers can read. Show the hours each volunteer has given.
4. About 150 volunteers and 4 coordinators will use it. Everyone signs in with their own account. Volunteers manage their own sign-ups;
   coordinators can edit shifts, see everyone, and add or remove coordinators.
5. The food bank's partner organization wants to pull the volunteer hours into their own reporting regularly.
6. Volunteers should be able to upload a photo of themselves for their volunteer badge, and coordinators can see it next to their sign-ups.
7. You need to download the shift roster for each day to print, and a hours summary for the annual report.
8. Wrap-up: you want to see that everything works and have the instructions written down for the other coordinators.
