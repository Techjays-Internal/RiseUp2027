# YardFlow SteerCo, 15 December 2026: for Larkspur's SteerCo

## Headline

YardFlow is Amber, not the Green we reported at the last 3 SteerCos, because the carrier data due on 20 November 2026 must reach us by 17 December 2026 to keep UAT on 4 January 2027 [K:status.overall] [K:status.last_reported] [K:schedule.carrier_data_due] [K:schedule.data_needed_by].

## Risks that need you

1. **Carrier data.** The carrier list, SCAC codes and dock rules Larkspur agreed to send by 20 November 2026 are 15 working days late [K:schedule.carrier_data_due] [K:schedule.carrier_data_days_late] [P:sow.md#5.1]. We need 10 working days once they arrive, so they must reach us by 17 December 2026 [K:schedule.integration_days_needed] [K:schedule.data_needed_by] [M:mail/2026-11-23-carrier-master-data.md#m5]. Dana Ortiz is away until 14 December, so please name someone to send them [M:mail/2026-11-23-carrier-master-data.md#m6].
2. **Extra requests.** We agreed 4 additions Marcus Webb asked for by mail without the change request the SOW requires [K:scope.asks_count] [M:mail/2026-11-05-hazmat-flag.md#m2] [P:sow.md#9.2]. At the SOW rate they come to USD 9,020, above the USD 5,000 Marcus may approve, so they need Grace Holloway's signature [K:scope.asks_usd] [K:scope.over_delegate_limit].
3. **Carrier bookings after go-live.** RouteGrid retires the interface YardFlow uses on 1 February 2027, 17 days after go-live; we are planning the move [K:vendor.cutoff_date] [K:vendor.days_after_go_live] [S:standups/2026-12-01.md#p3].

## Also watching

- Some overnight bookings still fail our tests; the fix is under way [R:sprints/sprint-12.md#s3] [T:YF-250].
- Good news: Reno wants a second pilot in February; we will send a change request [M:mail/2026-12-07-timeline.md#m3] [P:sow.md#9.1].

## ROI so far

- Measured: Stockton dwell time down 18.0%, from 96.0 to 78.7 minutes, 2 November to 4 December 2026, against a 20% target [K:roi.ROI-03].
- Promised: dwell time 20% lower by go-live, a commitment we are working towards [K:roi.ROI-02].
- Promised: 35% fewer manual scheduling hours within 90 days of go-live, a commitment we are working towards [K:roi.ROI-01].

## Decisions needed

1. **Keep or move the dates.** Options: A) keep UAT on 4 January 2027 and go-live on 15 January 2027 [K:plan.uat] [K:plan.go_live]; B) move go-live to 29 January 2027 [K:decision.d1.option_b_go_live]. We recommend A) if the carrier data reaches us by 17 December 2026, otherwise B) [K:schedule.data_needed_by]. Decide by 17 December 2026 [K:decision.d1.decide_by]; waiting longer loses the 10 working days notice needed to move UAT [K:plan.uat_notice_days] [P:sow.md#5.2]. Who decides: Grace Holloway, please, as moves over 5 working days need the sponsor [K:decision.d1.who].
2. **Sign the extra requests.** Options: A) one change request for all 4, USD 9,020, so the last 2 can be built [K:scope.asks_count] [K:scope.asks_usd] [K:scope.asks_left_count]; B) keep the 2 already built, USD 3,280, and drop the other 2 [K:scope.asks_done_count] [K:scope.asks_done_usd]. We recommend A), as the night-shift tab helps your night crew [M:mail/2026-12-03-night-shift-tab.md#m1]. Decide by 17 December 2026 [K:decision.d2.decide_by]; waiting pushes the last 2 past UAT [K:scope.asks_left_count]. Who decides: Grace Holloway, please, as USD 9,020 is above the USD 5,000 Marcus Webb may approve [K:decision.d2.who].

## What we are doing

- Chasing the carrier data while building with 40 sample carriers; about 70% of the carrier work is done [R:sprints/sprint-09.md#s3] [R:sprints/sprint-12.md#s3].
- Preparing UAT scripts and test data for 4 January [R:sprints/sprint-12.md#s4].
- Scheduling the 6 days of work to move to RouteGrid's new interface, with our decision by 22 December 2026 [K:vendor.effort_days] [K:decision.d3.decide_by].
