**Project id:** retail-inventory

**Type:** dashboard

**Who you are:** the purchasing lead for a regional chain of 14 hardware stores.

**What you want:** an interactive dashboard (your colleague mentioned Plotly Dash; the assistant will suggest the tool) showing which products are running low or overstocked in each store, so you
can decide what to reorder and what to move between stores.

**Starting files:** a weekly inventory snapshot per store and product, and a product list with supplier and unit
cost, in a `data` folder, plus a short note describing the columns. About 400 products (each store carries most of them), 14 stores, two years of
weekly snapshots.

**The stages, in order** (these are what you need done, not what to say):
1. A first version showing current stock against typical weekly sales for each store, with the problem items easy to spot.
2. The snapshot files are big and new ones come every week. The IT group set up a MySQL database for this (host,
   port, database name, username and password were given to you). Load the data into it and have the dashboard read from it.
3. Add filters (store, supplier, product category) and a suggested reorder quantity for each item.
4. The store managers and two buyers, about 20 people, will use it. Each should have their own sign-in. You and
   one other buyer should be able to add and remove people. Store managers should see their own store.
5. The finance team's reporting tool wants to pull the reorder suggestions every night.
6. The weekly snapshot arrives as a file. You want to upload it through the app yourself. Sometimes a week is re-sent, or the file is wrong.
7. You want to send suppliers a list of what you're ordering from them: download it per supplier.
8. Wrap-up: you want to see that everything works and have the instructions written down for the buyers.
