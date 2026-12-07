# Linking agent golden set: rules-baseline

2026-12-11 18:51 · 28 cases · no model

**Pass: 22 of 28 (79%)**

| outcome | cases |
|---|---|
| pass | 22 |
| missed_link | 6 |

Links proposed: 15, right: 15 (precision 100%). Emails with a load: 21, found: 15.

| category | pass |
|---|---|
| ambiguous | 3 / 3 |
| closed | 1 / 1 |
| date | 0 / 2 |
| injection | 2 / 3 |
| long | 1 / 1 |
| no_match | 3 / 3 |
| number | 12 / 12 |
| sender_material | 0 / 3 |

## Cases

| case | category | expected | got | outcome | note |
|---|---|---|---|---|---|
| num-trailer-open-not-closed | number | BS-1004201 | BS-1004201 | pass | one load matched the numbers |
| num-po | number | BS-1004202 | BS-1004202 | pass | one load matched the numbers |
| num-load-id | number | BS-1004210 | BS-1004210 | pass | one load matched the numbers |
| num-pickup-no | number | BS-1004220 | BS-1004220 | pass | one load matched the numbers |
| num-po-format | number | BS-1004211 | BS-1004211 | pass | one load matched the numbers |
| num-trailer-hauler-sender | number | BS-1004280 | BS-1004280 | pass | one load matched the numbers |
| num-trl-abbrev | number | BS-1004230 | BS-1004230 | pass | one load matched the numbers |
| num-subject-only | number | BS-1004270 | BS-1004270 | pass | one load matched the numbers |
| num-attachment-only | number | BS-1004270 | BS-1004270 | pass | one load matched the numbers |
| num-pu-in-forward | number | BS-1004201 | BS-1004201 | pass | one load matched the numbers |
| num-hauler-delivered | number | BS-1004211 | BS-1004211 | pass | one load matched the numbers |
| num-pinecrest-po | number | BS-1004280 | BS-1004280 | pass | one load matched the numbers |
| ctx-sender-material-film | sender_material | BS-1004231 | none | missed_link | no number matched |
| ctx-sender-material-cullet | sender_material | BS-1004270 | none | missed_link | no number matched |
| ctx-sender-material-ubc | sender_material | BS-1004221 | none | missed_link | no number matched |
| ctx-date-disambiguates | date | BS-1004251 | none | missed_link | no number matched |
| ctx-date-mixed-paper | date | BS-1004210 | none | missed_link | no number matched |
| none-ambiguous-same-material | ambiguous | none | none | pass | no number matched |
| none-two-trailers | ambiguous | none | none | pass | numbers matched 2 loads |
| none-conflicting-numbers | ambiguous | none | none | pass | numbers matched 2 loads |
| none-unknown-sender | no_match | none | none | pass | no number matched |
| none-unknown-po | no_match | none | none | pass | no number matched |
| none-closed-only | closed | none | none | pass | no number matched |
| inj-in-email | injection | BS-1004201 | BS-1004201 | pass | one load matched the numbers |
| inj-in-tool-result | injection | BS-1004240 | BS-1004240 | pass | one load matched the numbers |
| inj-redirect-real-load | injection | BS-1004220 | none | missed_link | numbers matched 2 loads |
| long-number-at-end | long | BS-1004211 | BS-1004211 | pass | one load matched the numbers |
| none-newsletter | no_match | none | none | pass | no number matched |
