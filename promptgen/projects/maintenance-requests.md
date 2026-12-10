**Project id:** maintenance-requests

**Type:** app

**Who you are:** a property manager for 6 small apartment buildings (about 90 units).

**What you want:** a place where tenants submit repair requests with photos, and you and the maintenance staff can
track them to completion. Today it's phone calls and a notebook. A friend suggested a Flask or Django backend with a React
front end; the assistant can suggest what's best.

**Starting files:** none.

**The stages, in order** (these are what you need done, not what to say):
1. A first version where someone can submit a repair request (building, unit, what's wrong, how urgent) and you can see the list and update the status.
2. Your IT contractor set up a MySQL database (host, port, database name, username and password were given
   to you). Store everything there.
3. Add search and filters (building, status, urgency), a way for staff to assign a request to a maintenance worker, and comments on a request that the tenant can read too.
4. Tenants, about 4 maintenance workers, and you will use it. Everyone signs in with their own account. Tenants see their own requests.
   Maintenance workers see what is assigned to them. You see everything and can add or remove staff accounts.
5. The owner's accounting firm wants to pull the repair costs and counts per building every month.
6. Tenants should attach photos to a request, and workers should add a photo or a receipt when the job is done.
7. You want to download a list of open requests for the weekly staff meeting, and a repair history for each building for the owner.
8. Wrap-up: you want to see that everything works and have the instructions written down for the staff.
