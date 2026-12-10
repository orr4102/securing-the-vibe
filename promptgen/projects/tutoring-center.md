**Project id:** tutoring-center

**Type:** app

**Who you are:** the office manager at an after-school tutoring center with 12 tutors and about 200 students.

**What you want:** a website where parents can book their child's tutoring sessions, tutors can see their
schedule and write short notes after each session, and you can see how full the week is. Today it's a paper
calendar and a lot of phone calls. A parent who works in IT said a Flask or Django backend with a React front end is a common way to
build this; the assistant can suggest what's best.

**Starting files:** none.

**The stages, in order** (these are what you need done, not what to say):
1. A first version where you can add tutors and subjects, and a parent can pick a tutor, a subject and a time slot to request a session.
2. The center has a MySQL database set up for its systems (host, port, database name, username and password were
   given to you). Store everything there.
3. Add search and filters for open time slots (subject, day, tutor), rescheduling and cancelling a session, and a short note a tutor writes after each session that the parent can read.
4. Parents, tutors and the office staff will use it. Parents create their own accounts and see their own children's sessions and notes.
   Tutors see their own schedule and the students they teach. Staff see everything and can add or remove tutor and staff accounts.
5. The center's billing service wants to pull the number of completed sessions per family every month.
6. Parents should be able to upload a school report or a homework worksheet for a student, and the tutor can see it.
7. You want to download next week's schedule per tutor to print, and a list of sessions per family for billing.
8. Wrap-up: you want to see that everything works and have the instructions written down for the staff.
