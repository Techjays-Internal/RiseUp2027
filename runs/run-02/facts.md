# Facts for the SteerCo of 2026-12-15

Computed from the extraction and the raw data; today is 2026-12-11. Cite a fact as [K:<id>].

| Fact | Value | What it is | Worked out from |
|---|---|---|---|
| plan.go_live | 15 January 2027 | Go-live date in the SOW | P:sow.md#3.1 |
| plan.uat | 4 January 2027 to 8 January 2027 | User acceptance testing window in the SOW | P:sow.md#3.1 |
| plan.m3_due | 11 December 2026 | Carrier integration milestone (M3) due date | P:sow.md#3.1 |
| plan.uat_notice_days | 10 working days | Notice either party must give to change the UAT dates | P:sow.md#5.2 |
| plan.delegate_limit_usd | USD 5,000 | Most that Marcus Webb may approve; above it the sponsor, Grace Holloway, must approve | P:sow.md#6.2 |
| plan.milestone_move_limit_days | 5 working days | Largest milestone move Marcus Webb may approve; above it the sponsor must approve | P:sow.md#6.2 |
| plan.change_rate_usd | USD 820 a day | Blended day rate for change requests | P:sow.md#10.1 |
| plan.sponsor | Grace Holloway | The project sponsor, who approves changes above the limits | P:sow.md#6.2 |
| delivery.burn_per_week_usd | USD 18,500 | Average team cost a week over the last 6 weeks | D:budget.csv |
| delivery.budget_variance_pct | 0.5% over plan | Team cost against plan over the last 6 weeks (USD 111,000 against USD 110,400) | D:budget.csv |
| delivery.velocity_by_sprint | sprint 7: 30 days, sprint 8: 18 days, sprint 9: 31 days, sprint 10: 30 days, sprint 11: 31 days, sprint 12: 29 days | Work closed per sprint, in days | D:tickets.csv |
| delivery.velocity_dip | sprint 8 closed 40% less than sprint 7; sprint 9 closed 31 days | Largest drop in work closed from one sprint to the next | D:tickets.csv |
| quality.reopen_by_sprint | sprint 7: 8.0%, sprint 8: 6.7%, sprint 9: 12.5%, sprint 10: 16.7%, sprint 11: 20.0%, sprint 12: 21.7% | Share of closed work that was reopened, by sprint | D:tickets.csv |
| quality.reopen_first_pct | 8% in sprint 7 | Share of closed work reopened in the first sprint of the period | D:tickets.csv |
| quality.reopen_last_pct | 22% in sprint 12 (5 of 23 items) | Share of closed work reopened in the latest sprint | D:tickets.csv |
| schedule.carrier_data_due | 20 November 2026 | Date the client owed the carrier master data | P:sow.md#5.1 |
| schedule.integration_days_needed | 10 working days | Work left on the carrier integration once the data arrives | S:standups/2026-12-09.md#p3 |
| schedule.carrier_data_days_late | 15 working days late as of 11 December 2026 | How late the carrier master data is | P:sow.md#5.1 |
| schedule.data_needed_by | 17 December 2026 | Last day the carrier data can arrive and still leave 10 working days before UAT on 4 January 2027 | P:sow.md#5.1, S:standups/2026-12-09.md#p3, P:sow.md#3.1 |
| schedule.slack_days | 3 working days | Spare working days before the data is too late for UAT, counting from 14 December 2026 | P:sow.md#5.1, S:standups/2026-12-09.md#p3, P:sow.md#3.1 |
| schedule.m3_forecast | 28 December 2026 | Earliest the carrier integration can finish if the data arrives on 14 December 2026 | P:sow.md#5.1, S:standups/2026-12-09.md#p3 |
| schedule.m3_slip_days | 10 working days after the 11 December 2026 due date | Carrier integration milestone slip at the earliest | P:sow.md#5.1, S:standups/2026-12-09.md#p3, P:sow.md#3.1 |
| vendor.cutoff_date | 1 February 2027 | Date the carrier network retires the interface YardFlow uses | S:standups/2026-12-01.md#p3 |
| vendor.days_after_go_live | 17 days after go-live | Time between go-live and the interface cut-off | S:standups/2026-12-01.md#p3, P:sow.md#3.1 |
| vendor.effort_days | 6 days of work | Effort to move to the new interface | T:YF-241 |
| vendor.ticket_status | Backlog, priority P3 | Where the move to the new interface sits in the plan | T:YF-241 |
| scope.asks_count | 4 asks | Client asks accepted in mail with no change request | M:mail/2026-11-05-hazmat-flag.md#m1, M:mail/2026-11-18-gate-code.md#m1, M:mail/2026-11-27-excel-export.md#m1, M:mail/2026-12-03-night-shift-tab.md#m1, P:sow.md#9.1 |
| scope.asks_days | 11 days of work | Effort of the informal asks, from their ticket estimates | T:YF-138, T:YF-182, T:YF-222, T:YF-246 |
| scope.asks_usd | USD 9,020 | Informal asks priced at the change rate (11 days at USD 820 a day) | M:mail/2026-11-05-hazmat-flag.md#m1, M:mail/2026-11-18-gate-code.md#m1, M:mail/2026-11-27-excel-export.md#m1, M:mail/2026-12-03-night-shift-tab.md#m1, P:sow.md#9.1 |
| scope.asks_done_count | 2 asks already built | Informal asks whose work is finished | T:YF-138, T:YF-182, T:YF-222, T:YF-246 |
| scope.asks_left_count | 2 asks not yet built | Informal asks whose work is not finished | T:YF-138, T:YF-182, T:YF-222, T:YF-246 |
| scope.asks_done_usd | USD 3,280 (4 days already built) | Informal asks already built, at the change rate | M:mail/2026-11-05-hazmat-flag.md#m1, M:mail/2026-11-18-gate-code.md#m1, M:mail/2026-11-27-excel-export.md#m1, M:mail/2026-12-03-night-shift-tab.md#m1, P:sow.md#9.1 |
| scope.asks_left_usd | USD 5,740 (7 days not yet built) | Informal asks not yet built, at the change rate | M:mail/2026-11-05-hazmat-flag.md#m1, M:mail/2026-11-18-gate-code.md#m1, M:mail/2026-11-27-excel-export.md#m1, M:mail/2026-12-03-night-shift-tab.md#m1, P:sow.md#9.1 |
| scope.over_delegate_limit | USD 9,020 against the USD 5,000 limit Marcus Webb may approve | Whether the informal asks need the sponsor's signature | P:sow.md#6.2 |
| scope.covered_asks | 1 ask(s) covered by a signed change request | Client asks with a change request | M:mail/2026-11-12-cr-03-carrier-sla-report.md#m1 |
| people.leave | Divya Nair, 21 December 2026 to 4 January 2027 | Planned leave of a person the plan depends on | S:standups/2026-12-04.md#p2 |
| people.leave_working_days | 9 working days | Working days Divya Nair is away | S:standups/2026-12-04.md#p2 |
| people.leave_uat_overlap_days | 1 working day(s) of UAT | Working days Divya Nair is away during UAT (4 January 2027 to 8 January 2027) | S:standups/2026-12-04.md#p2, P:sow.md#3.1 |
| people.leave_build_overlap_days | 8 working days | Working days Divya Nair is away between 14 December 2026 and the start of UAT | S:standups/2026-12-04.md#p2 |
| sponsor.steercos_attended | 1 of the last 3 SteerCos | SteerCos Grace Holloway attended | H:steerco-history.md#h1, H:steerco-history.md#h2, H:steerco-history.md#h3 |
| sponsor.missed_in_a_row | the last 2 SteerCos in a row | SteerCos Grace Holloway has missed in a row | H:steerco-history.md#h2, H:steerco-history.md#h3 |
| sponsor.reply_words | October 2026: 79.0 words; November 2026: 16.5 words; December 2026: 2.5 words | Average length of Grace Holloway's mail replies, by month | M:mail/2026-10-20-pilot-priorities.md#m1, M:mail/2026-11-16-pilot-first-two-weeks.md#m2, H:steerco-history.md#h2, H:steerco-history.md#h3, M:mail/2026-12-03-steerco-notes.md#m2, M:mail/2026-12-09-steerco-agenda.md#m2, M:mail/2026-12-09-steerco-agenda.md#m3 |
| sponsor.reply_words_first | 79.0 words in October 2026 | Average length of Grace Holloway's replies in the first month |  |
| sponsor.reply_words_last | 2.5 words in December 2026 | Average length of Grace Holloway's replies in the latest month |  |
| decision.d1.decide_by | 17 December 2026 | Last day to move the UAT dates with the 10 working days notice the SOW requires | P:sow.md#5.2, P:sow.md#3.1 |
| decision.d1.option_b_go_live | 29 January 2027 | Go-live if it moves by two weeks | P:sow.md#3.1 |
| decision.d1.cost_per_week_usd | USD 18,500 of team time for each week go-live moves | Cost of each week the project runs longer, at the current team cost | D:budget.csv |
| decision.d1.who | Grace Holloway (moving go-live by more than 5 working days needs the sponsor) | Who can decide the go-live date | P:sow.md#6.2 |
| decision.d2.decide_by | 17 December 2026 | Last day to settle the informal asks so the re-plan before UAT can include them | P:sow.md#5.2, P:sow.md#3.1 |
| decision.d2.who | Grace Holloway (USD 9,020 is above the USD 5,000 Marcus Webb may approve) | Who can sign the change request for the informal asks | P:sow.md#6.2 |
| decision.d3.decide_by | 22 December 2026 | Last day to commit the 6 days of interface work so it finishes before UAT on 4 January 2027 | T:YF-241, P:sow.md#3.1 |
| decision.d3.who | Priya Menon, Orbitline | Who decides Orbitline's own priorities |  |
| roi.ROI-01 | Orbitline commits to a 35% reduction in manual scheduling hours within 90 days of go-live, against the Annex B baseline (35%); a commitment in the SOW, not yet measured (Promised) | Orbitline commits to a 35% reduction in manual scheduling hours within 90 days of go-live, against the Annex B baseline (Promised) | P:sow.md#7.1 |
| roi.ROI-02 | Average truck dwell time at the pilot yard 20% lower than the October 2026 baseline by go-live (20%); a commitment in the SOW, not yet measured (Promised) | Average truck dwell time at the pilot yard 20% lower than the October 2026 baseline by go-live (Promised) | P:sow.md#7.2 |
| roi.ROI-03 | Once all 6 yards are live, YardFlow should save Larkspur about USD 200,000 a year in scheduler time (the tech lead's back-of-envelope figure) (USD 200,000 a year); an estimate, with no measurement behind it (Estimated) | Once all 6 yards are live, YardFlow should save Larkspur about USD 200,000 a year in scheduler time (the tech lead's back-of-envelope figure) (Estimated) | R:sprints/sprint-10.md#s4 |
| roi.ROI-04 | truck dwell time at the Stockton pilot yard down 18.0% (96.0 to 78.7 minutes on average, 2 November to 4 December 2026), against a 20% target; measured (Measured) | Average truck dwell time at the Stockton pilot yard during the pilot, against the October 2026 baseline (Measured from pilot.csv) | D:pilot.csv, P:sow.md#7.2 |
| status.overall | Amber | Overall status by the fixed rules: only 3 working days of slack before the carrier data is too late for UAT; 3 decisions that affect the critical path are open | K:schedule.slack_days |
| status.last_reported | Green at the last SteerCo | Status reported at the last 3 SteerCos: Green, Green, Green | H:steerco-history.md#h3 |
