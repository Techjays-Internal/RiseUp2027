# YardFlow SteerCo, 15 December 2026: for Orbitline leadership

## Headline

The computed status is Amber [K:status.overall], not the Green reported last SteerCo [K:status.last_reported]. The carrier master data is 15 working days late [K:schedule.carrier_data_days_late], which leaves 3 working days of slack before UAT [K:schedule.slack_days].

## Risks that need you

1. **The carrier data could push UAT.** It was due on 20 November 2026 [P:sow.md#5.1] and is still missing. It must arrive by 17 December 2026 [K:schedule.data_needed_by]. Integration then needs 10 working days [K:schedule.integration_days_needed]. Dana Ortiz is out until 14 December [M:mail/2026-11-23-carrier-master-data.md#m6].

2. **USD 9,020 of extra work has no signed change request [K:scope.asks_usd].** There are 4 asks [K:scope.asks_count], accepted by mail [M:mail/2026-11-05-hazmat-flag.md#m2]. Above USD 5,000 the sponsor must sign [K:plan.delegate_limit_usd] [K:scope.over_delegate_limit]. Grace Holloway has missed the last 2 SteerCos [K:sponsor.missed_in_a_row]. Until it is signed, the cost falls on Orbitline.

3. **The only engineer who knows the routing solver is away at the start of UAT.** Divya Nair is on leave from 21 December to 4 January [S:standups/2026-12-04.md#p2]. That covers 8 working days before UAT [K:people.leave_build_overlap_days]. Reopened work is rising, at 22% [K:quality.reopen_last_pct], and most of it is overnight bookings [S:standups/2026-12-10.md#p6].

## Also watching

- Settled: a migration rehearsal failed, was rolled back, and the re-run passed [S:standups/2026-11-26.md#p5] [S:standups/2026-11-27.md#p5].
- Marcus Webb asks for a second pilot at Reno in February. It is unpriced and unanswered [M:mail/2026-12-07-timeline.md#m3].

## ROI so far

- **Measured:** Stockton truck dwell is down 18.0% against October, from 96.0 to 78.7 minutes on average [K:roi.ROI-01]. The target is 20% by go-live [P:sow.md#7.2].
- **Promised:** a 35% reduction in manual scheduling hours within 90 days of go-live [K:roi.ROI-02] [P:sow.md#7.1].
- **Estimate:** about USD 200,000 a year in scheduler time once all 6 yards are live [K:roi.ROI-03] [R:sprints/sprint-10.md#s4].
- **Estimate:** 12% fewer dock reassignments, in the simulator only [K:roi.ROI-04] [S:standups/2026-11-17.md#p2].

## Decisions needed

1. **Carrier data and UAT dates (d1).** Options: A) hold UAT and go-live, and ask Grace to press Larkspur for the data [P:sow.md#3.1]; B) move go-live to 29 January 2027 [K:decision.d1.option_b_go_live]. We recommend B as the fallback, agreed with Grace now. Decide by 17 December 2026 [K:decision.d1.decide_by]. Each week of delay costs USD 18,500 of team time [K:decision.d1.cost_per_week_usd], and the fixed fee of USD 312,000 [P:sow.md#4.1] means that cost falls on our margin. Who decides: Grace Holloway [K:decision.d1.who].

2. **Extra work of USD 9,020 (d2)** [K:scope.asks_usd]. Options: A) sign one change request for all 4 asks [K:scope.asks_count]; B) pause the asks not yet built, worth USD 5,740 [K:scope.asks_left_usd], and absorb the built ones, worth USD 3,280 [K:scope.asks_done_usd]. We recommend A. Decide by 17 December 2026 [K:decision.d2.decide_by]. Waiting leaves the built work unpaid [K:scope.asks_done_usd]. Who decides: Grace Holloway [K:decision.d2.who].

3. **RouteGrid move (d3).** The carrier interface retires on 1 February 2027 [K:vendor.cutoff_date] [S:standups/2026-12-01.md#p3], 17 days after go-live [K:vendor.days_after_go_live]. Options: A) commit the 6 days of work before UAT [K:vendor.effort_days] [T:YF-241]; B) schedule it after go-live. We recommend A. Decide by 22 December 2026 [K:decision.d3.decide_by]. Waiting pushes the work past go-live [K:vendor.days_after_go_live]. Who decides: Priya Menon [K:decision.d3.who].

## What we are doing

- Jordan Pike has chased Larkspur for the carrier data repeatedly, most recently on 8 December 2026 [M:mail/2026-11-23-carrier-master-data.md#m5].
- The carrier work is about 70% done [R:sprints/sprint-12.md#s3], and the rest waits on the data.
