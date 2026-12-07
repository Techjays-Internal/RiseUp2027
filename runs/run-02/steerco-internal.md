# YardFlow SteerCo, 15 December 2026: for Orbitline leadership

## Headline

YardFlow is Amber [K:status.overall], not the Green reported so far [K:status.last_reported] [R:sprints/sprint-12.md#s1]. Larkspur's carrier data, due 20 November 2026, must arrive by 17 December 2026 or UAT on 4 January 2027 slips [P:sow.md#5.1] [K:schedule.data_needed_by].

## Risks that need you

1. **UAT and go-live slip if the carrier data misses 17 December 2026**, costing us USD 18,500 a week; it is 15 working days late and Dana Ortiz is away until 14 December 2026 [K:schedule.data_needed_by] [K:decision.d1.cost_per_week_usd] [K:schedule.carrier_data_days_late] [M:mail/2026-11-23-carrier-master-data.md#m6].
2. **USD 9,020 of extra work is unsigned and at our cost**: we accepted 4 of Marcus Webb's requests; above USD 5,000 only Grace Holloway can sign [K:scope.asks_usd] [K:scope.asks_count] [K:scope.over_delegate_limit] [M:mail/2026-11-05-hazmat-flag.md#m2] [P:sow.md#9.2].
3. **Carrier bookings stop 17 days after go-live** when RouteGrid retires its current interface on 1 February 2027; the 6-day move is unscheduled [K:vendor.days_after_go_live] [K:vendor.cutoff_date] [K:vendor.effort_days] [K:vendor.ticket_status] [S:standups/2026-12-01.md#p3] [T:YF-241].

## Also watching

- Divya Nair, sole expert on the routing engine, is away 21 December 2026 to 4 January 2027, while reopened work rose from 8% to 22%, mostly in her area [K:people.leave] [K:quality.reopen_first_pct] [K:quality.reopen_last_pct] [S:standups/2026-12-04.md#p2] [S:standups/2026-12-10.md#p6].
- Grace Holloway attended 1 of the last 3 SteerCos and may join late; Marcus Webb cannot approve these decisions [K:sponsor.steercos_attended] [M:mail/2026-12-09-steerco-agenda.md#m3] [P:sow.md#6.2].
- Good news: the Reno yard wants a second pilot in February; we owe a reply and a change request [M:mail/2026-12-07-timeline.md#m3].

## ROI so far

- Measured: Stockton dwell is 18% below October from 2 November to 4 December 2026, against a 20% target [K:roi.ROI-04].
- Promised: dwell 20% below the October 2026 baseline by go-live [K:roi.ROI-02].
- Promised: 35% fewer manual scheduling hours within 90 days of go-live [K:roi.ROI-01].
- Estimate: USD 200,000 a year in scheduler time across all 6 yards [K:roi.ROI-03].

## Decisions needed

1. **Move go-live?** Options: A) hold 15 January 2027, which needs the data by 17 December 2026; B) move to 29 January 2027 [K:plan.go_live] [K:schedule.data_needed_by] [K:decision.d1.option_b_go_live]. We recommend A, switching to B if the data misses that date. Decide by 17 December 2026 [K:decision.d1.decide_by]; each week of delay costs USD 18,500 [K:decision.d1.cost_per_week_usd]. Who decides: the sponsor, Grace Holloway, as this is above Marcus Webb's limit [K:decision.d1.who].
2. **Sign the extra work?** Options: A) one change request for all 4 at USD 9,020; B) absorb the 2 built, USD 3,280, and charge the 2 unbuilt, USD 5,740 [K:scope.asks_count] [K:scope.asks_usd] [K:scope.asks_done_count] [K:scope.asks_done_usd] [K:scope.asks_left_usd]. We recommend B, as we told Marcus no paperwork was needed [M:mail/2026-11-05-hazmat-flag.md#m2]. Decide by 17 December 2026 [K:decision.d2.decide_by]; waiting means building USD 5,740 at our cost [K:scope.asks_left_usd]. Who decides: the sponsor, Grace Holloway, as USD 9,020 is above Marcus Webb's limit [K:decision.d2.who].
3. **Staff the RouteGrid move now?** Options: A) give the 6 days to someone other than Sameer Khan before UAT on 4 January 2027; B) do it after go-live, before the 1 February 2027 cut-off [K:vendor.effort_days] [K:plan.uat] [K:vendor.cutoff_date]. We recommend A, as Sameer is needed on the carrier work [T:YF-165]. Decide by 22 December 2026 [K:decision.d3.decide_by]; later, a miss stops carrier bookings 17 days after go-live [K:vendor.days_after_go_live]. Who decides: Priya Menon [K:decision.d3.who].

## What we are doing

- Chasing the data since 23 November 2026; about 70% of the carrier work is built [M:mail/2026-11-23-carrier-master-data.md#m1] [R:sprints/sprint-12.md#s3].
- Preparing UAT scripts and test data for 4 January 2027 [R:sprints/sprint-12.md#s4] [K:plan.uat].
