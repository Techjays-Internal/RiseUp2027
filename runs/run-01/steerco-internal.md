# YardFlow SteerCo, 15 December 2026: for Orbitline leadership

## Headline

Amber, not the Green in the tech lead's reports and at the last 3 SteerCos [K:status.overall] [K:status.last_reported] [R:sprints/sprint-12.md#s1]: Larkspur's carrier data, due 20 November 2026, must land by 17 December 2026 or UAT slips [K:schedule.carrier_data_due] [K:schedule.data_needed_by].

## Risks that need you

1. **Go-live.** The carrier data is 15 working days late and Dana Ortiz is away until 14 December [K:schedule.carrier_data_days_late] [M:mail/2026-11-23-carrier-master-data.md#m6]. Integration needs 10 working days after it lands, leaving 3 working days of slack before UAT moves [K:schedule.integration_days_needed] [K:schedule.slack_days] [S:standups/2026-12-09.md#p3].
2. **Unsigned extra work.** We accepted 4 requests from Marcus by mail with no change request [K:scope.asks_count] [M:mail/2026-11-05-hazmat-flag.md#m2] [P:sow.md#9.2]. At USD 9,020 they exceed his USD 5,000 limit; our margin carries them until Grace signs [K:scope.asks_usd] [K:scope.over_delegate_limit].
3. **Carrier bookings could stop on 1 February 2027.** RouteGrid retires our interface then, 17 days after go-live, and the 6 days of work to move are unscheduled [K:vendor.cutoff_date] [K:vendor.days_after_go_live] [K:vendor.effort_days] [S:standups/2026-12-01.md#p3] [R:sprints/sprint-11.md#s3].

## Also watching

- Divya Nair, sole routing-engine expert, is away 8 working days before UAT and 1 day of it [K:people.leave_build_overlap_days] [K:people.leave_uat_overlap_days] [S:standups/2026-12-04.md#p2].
- Reopened work rose from 8% to 22% of what we close, mostly overnight bookings [K:quality.reopen_first_pct] [K:quality.reopen_last_pct] [R:sprints/sprint-12.md#s3].
- Grace attended 1 of the last 3 SteerCos and may join late; Marcus offers to cover decisions he cannot approve [K:sponsor.steercos_attended] [M:mail/2026-12-09-steerco-agenda.md#m3].

## ROI so far

- Measured: Stockton dwell time down 18.0% from 2 November to 4 December 2026, against a 20% target [K:roi.ROI-03].
- Promised: dwell time 20% lower by go-live [K:roi.ROI-02].
- Promised: 35% fewer manual scheduling hours within 90 days of go-live [K:roi.ROI-01].
- Estimate: a back-of-envelope USD 200,000 a year in scheduler time once all 6 yards are live [K:roi.ROI-04].

## Decisions needed

1. **Go-live.** Options: A) hold UAT on 4 January 2027 [K:plan.uat]; B) move go-live to 29 January 2027 [K:decision.d1.option_b_go_live]. We recommend A) if the data lands by 17 December 2026, otherwise B) with a change request for the delay [K:schedule.data_needed_by] [P:sow.md#5.1]. Decide by 17 December 2026 [K:decision.d1.decide_by]; each week of delay costs us USD 18,500 [K:decision.d1.cost_per_week_usd]. Who decides: Grace Holloway, as a move over 5 working days exceeds Marcus's limit [K:decision.d1.who].
2. **Extra work.** Options: A) one change request for all 4, USD 9,020 [K:scope.asks_count] [K:scope.asks_usd]; B) carry the 2 built, USD 3,280, and charge for the rest [K:scope.asks_done_count] [K:scope.asks_done_usd]. We recommend A), pausing unbuilt work until signed [P:sow.md#9.2]. Decide by 17 December 2026 [K:decision.d2.decide_by]; waiting leaves USD 3,280 unpaid at our cost [K:scope.asks_done_usd]. Who decides: Grace Holloway, as USD 9,020 exceeds Marcus Webb's USD 5,000 [K:decision.d2.who].
3. **RouteGrid's new interface.** Options: A) schedule the 6 days now, not with Sameer Khan, who owns the carrier data work [K:vendor.effort_days] [T:YF-241] [T:YF-165]; B) leave it until after go-live. We recommend A). Decide by 22 December 2026 [K:decision.d3.decide_by]; later, it collides with UAT, and bookings stop on 1 February 2027 if it slips [K:vendor.cutoff_date]. Who decides: Priya Menon [K:decision.d3.who].

## What we are doing

- Chasing the data while building on 40 sample carriers; the carrier work is about 70% done [R:sprints/sprint-09.md#s3] [R:sprints/sprint-12.md#s3].
- Preparing UAT scripts and test data for 4 January; fixing the overnight-booking cases [R:sprints/sprint-12.md#s4] [T:YF-250].
