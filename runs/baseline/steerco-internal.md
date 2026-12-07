# YardFlow SteerCo, 15 December 2026: Delivery Manager's internal update for Orbitline leadership

## Headline

YardFlow is Red. M3 (carrier integration, due 11 December) is missed: Larkspur's carrier master data, due 20 November, has not arrived. UAT on 4 January and go-live on 15 January hold only if it reaches us by 16 December. The pilot is working (Stockton dwell down 18%), but Grace Holloway, who asked for no surprises, has heard only Green from us; she must hear this before Tuesday.

## Risks that need you

1. **Go-live at risk; M3 invoice (about USD 62k at an even split) on hold.** Three chasers, no date; Dana Ortiz is out until 14 December. Integration needs 10 working days once the data lands, and 16 December is also the last day to give the 10 working days' notice for moving UAT (clause 5.2). Each week of slip moves go-live about a week and costs us about USD 18.5k in team time on a fixed fee. Grace may join late, and her stand-in, Marcus Webb, cannot approve moving a milestone more than 5 working days (clause 6.2).
2. **Carrier bookings stop on 1 February.** RouteGrid retires its v1 API 17 days after go-live. The 6-day move to v2 (YF-241) is an unscheduled P3, and we have not told Larkspur.
3. **One person holds the routing solver.** Divya Nair, the only engineer who knows it, is on leave 21 December to 4 January; the docs are thin. Reopens rose from 2 to 5 a sprint, mostly overnight bookings, which hit the night crew (one of Grace's three priorities).

## Also watching

- **Unbilled scope:** I agreed four asks from Marcus without change requests: 11 days, USD 9,020 at our USD 820 day rate (two delivered, two open).
- **Reno pilot:** Marcus wants a second pilot in February. Good news, but it needs a priced change signed by Grace.

## ROI so far

- **Dwell time:** October 96 minutes; pilot 78.7 (2 November to 4 December), down 18% against a 20% target due by go-live. Weekly: 81, 87, 82, 75, 70 minutes, so the last two weeks (down 25%) beat it, on small samples (about 20 visits a week).
- **Scheduling hours:** the 35% cut due within 90 days of go-live cannot be shown yet (the Annex B baseline is not in our files), so the sprint 10 report's back-of-envelope saving of about USD 200k a year is unproven; keep it out of client material.
- **Our side:** team cost USD 111,000 against USD 110,400 planned over the six weeks to 11 December (0.5% over), on USD 316,100 contracted (fee plus CR-03).

## Decisions needed

1. Report Red on 15 December, and have Priya Menon call Grace first: the news, the data by 16 December, and Grace in the room for the decisions.
2. If the data misses 16 December, serve the UAT change notice that day and raise a change request for the delay cost, as Larkspur missed its clause 5.1 date.
3. Fund the RouteGrid v2 move ourselves (6 days, about USD 3k), have it live before 1 February, and tell Larkspur on 15 December.
4. Lend us a senior engineer to shadow Divya from 14 December and cover her leave (about USD 9k), or accept the risk with Rohan Mehta as cover.
5. Write off the two delivered asks (USD 3,280) as goodwill, and say so to Larkspur; the two open ones (USD 5,740) and Reno go ahead only on signed change requests.

## What we are doing

- Sameer Khan starts the day the data lands (screens run on 40 sample carriers meanwhile); fallback UAT dates will be ready for Tuesday.
- Divya finishes the overnight-booking fix (YF-250) and hands the solver to Rohan by 18 December.
- Rohan is checking whether the blocked carrier work can go straight onto v2.
- No new work without a signed change request; we are asking Larkspur to confirm its UAT testers (clause 5.2).
- Status now tracks milestones and client dependencies, not sprint burn; Grace gets the dwell trend weekly, as she asked.
