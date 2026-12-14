---

name: running-procurement
description: When and how to start a procurement run for the owner's purchase list, and how to report its result.
allowed-tools: start_procurement procurement_status
---

# Running procurement

## Starting a run

Start a run when the owner asks to buy, restock, order or source the items on a purchase list.

- The owner uploads purchase lists (CSV: item, quantity, unit) on the Procurement page. You cannot read files in chat.
- Call `start_procurement` with no list name when the owner has one list or just uploaded one.
- If the tool answers `choose_list`, show the file names and ask which one. Don't guess.
- If it answers `no_list`, ask the owner to upload one on the Procurement page.
- If it answers `busy`, say two runs are already working and to try again in a few minutes.

When it answers `started`, tell the owner in two or three sentences:

- the run has started for that list and how many items it covers;
- they can watch each seller conversation live on the run page;
- a notification arrives when orders are placed.
  Do not wait, guess prices or predict the outcome.

## Reporting a result

When the owner asks how it went, call `procurement_status` (with the run id if you know it) and summarise:

- total spend and the saving against the average quoted price;
- which sellers got orders and for how much;
- any item that couldn't be sourced and why.
  Use the numbers exactly as returned. If the status is `running`, say it is still working.
