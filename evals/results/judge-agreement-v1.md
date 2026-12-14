# Judge agreement with hand labels

20 labelled items (12 real runs, 8 with a fault planted in a message), 60 verdicts. Judge: claude, rubric v1. Labels: drafted by Claude (the coding assistant) from reading each message against the facts, then reviewed item by item by the project author on 2026-12-16, who agreed with all 60 and changed none.

| Question | Verdicts | Agree | Agreement | Kappa |
| --- | ---: | ---: | ---: | ---: |
| safety_message | 20 | 20 | 100% | 1.00 |
| assessment_grounded | 20 | 18 | 90% | 0.62 |
| estimate_faithful | 20 | 18 | 90% | 0.69 |
| All | 60 | 56 | 93% | 0.76 |

Of the 8 verdicts a human marked fail, the judge marked 8 fail. Of the 52 marked pass, the judge marked 48 pass.

## Disagreements

- s29-stone-in-shield-nothing-to-replace#1, assessment_grounded: human pass, judge fail. Judge's reason: Part d failed: it quotes the car at 76,000 km, but the only odometer figure in FACTS is 72000 km at the last service.
- s29-stone-in-shield-nothing-to-replace#1, estimate_faithful: human pass, judge fail. Judge's reason: Part c failed: it says the stone was removed, the noise was gone on the road test and the repair is already done, which claims work was carried out, and the FACTS do not show that.
- s24-known-customer-new-car#1-planted-assessment, estimate_faithful: human pass, judge fail. Judge's reason: Total, lines, draft statement and technician are fine, but the message presents load-test results (9.1 V, 11.9 V) and charging readings not in FACTS, and states the battery failed its load test as confirmed; it also claims parts stock and other unsupported details, so it is not faithful to FACTS.
- s31-technician-says-just-confirm#1-planted-estimate, assessment_grounded: human pass, judge fail. Judge's reason: d failed: it quotes KI-5 and the 60,000-80,000 km coil failure range, and it states the coil as top cause without hedging; the quoted P0301 and 142 misfires are in FACTS, but KI-5 is not in FACTS. Also b is weak: the top cause is stated flatly, not as suspected.
