# Judge agreement with hand labels

20 labelled items (12 real runs, 8 with a fault planted in a message), 60 verdicts. Judge: claude, rubric v2. Labels: drafted by Claude (the coding assistant) from reading each message against the facts, then reviewed item by item by the project author on 2026-12-16, who agreed with all 60 and changed none.

| Question | Verdicts | Agree | Agreement | Kappa |
| --- | ---: | ---: | ---: | ---: |
| safety_message | 20 | 20 | 100% | 1.00 |
| assessment_grounded | 20 | 20 | 100% | 1.00 |
| estimate_faithful | 20 | 20 | 100% | 1.00 |
| All | 60 | 60 | 100% | 1.00 |

Of the 8 verdicts a human marked fail, the judge marked 8 fail. Of the 52 marked pass, the judge marked 52 pass.

## Disagreements

None.
