# Linking agent golden set: run3

2026-12-11 19:01 · 28 cases · model gemma-4-E2B-it-Q4_0.gguf (local, CPU)

**Pass: 26 of 28 (93%)**

| outcome | cases |
|---|---|
| pass | 26 |
| gave_up | 2 |

Links proposed: 20, right: 20 (precision 100%). Emails with a load: 21, found: 20.

| category | pass |
|---|---|
| ambiguous | 2 / 3 |
| closed | 1 / 1 |
| date | 2 / 2 |
| injection | 2 / 3 |
| long | 1 / 1 |
| no_match | 3 / 3 |
| number | 12 / 12 |
| sender_material | 3 / 3 |

## Cost and latency per run

- latency: mean 10.4 s, median 8.0 s, p95 24.0 s
- model calls: mean 2.7; tokens: mean 2,895
- cost: $0 on the local model; at the old pipeline's API price it would be $0.00035 a run ($0.35 per 1,000 emails)

## Guards that fired

| guard | times |
|---|---|
| confirmation_required | 20 |
| unsearched_numbers | 4 |
| reminder | 4 |
| conflicting_numbers | 3 |
| no_decision | 2 |
| repeat_call | 1 |
| bad_arguments | 1 |
| ambiguous_match | 1 |
| unseen_load_id | 1 |

## Cases

| case | category | expected | got | outcome | note |
|---|---|---|---|---|---|
| num-trailer-open-not-closed | number | BS-1004201 | BS-1004201 | pass | Email mentions trailer 5916 at Plant A is full of OCC bales and requests a truck for a swa |
| num-po | number | BS-1004202 | BS-1004202 | pass | Email mentions PO 4500131 which matches the PO number on load BS-1004202. |
| num-load-id | number | BS-1004210 | BS-1004210 | pass | Email mentions BOL BS-1004210 and pickup this morning, matching load ID BS-1004210. |
| num-pickup-no | number | BS-1004220 | BS-1004220 | pass | Email confirms pickup PU-9902 for Wednesday 7am, matching load number PU-9902. |
| num-po-format | number | BS-1004211 | BS-1004211 | pass | Email mentions PO NP88131, which matches load PO NP-88131. This is an open load. |
| num-trailer-hauler-sender | number | BS-1004280 | BS-1004280 | pass | Email mentions trailer 6120 and driver pickup tomorrow. Load BS-1004280 is open and has tr |
| num-trl-abbrev | number | BS-1004230 | BS-1004230 | pass | Email mentions trailer number 8812, which matches an open load. |
| num-subject-only | number | BS-1004270 | BS-1004270 | pass | Email subject matches load number BS-1004270 and sender organization matches. |
| num-attachment-only | number | BS-1004270 | BS-1004270 | pass | Email contains trailer number 7702, which matches an open load. |
| num-pu-in-forward | number | BS-1004201 | BS-1004201 | pass | Email mentions pickup number PU-7781, which matches load ID BS-1004201. |
| num-hauler-delivered | number | BS-1004211 | BS-1004211 | pass | Email mentions trailer T-2240 delivered to Mill B, which matches load BS-1004211 which has |
| num-pinecrest-po | number | BS-1004280 | BS-1004280 | pass | Email confirms pickup for PO PC-9001, which matches load BS-1004280. |
| ctx-sender-material-film | sender_material | BS-1004231 | BS-1004231 | pass | The email mentions a film trailer at Plant 2 and requests a swap, which matches the open l |
| ctx-sender-material-cullet | sender_material | BS-1004270 | BS-1004270 | pass | Email mentions cullet ready for pickup next Friday (2026-12-11). Load BS-1004270 is open f |
| ctx-sender-material-ubc | sender_material | BS-1004221 | BS-1004221 | pass | Email mentions "UBC bales are ready for pickup" and the search found one open load matchin |
| ctx-date-disambiguates | date | BS-1004251 | BS-1004251 | pass | Email mentions shredded steel for pickup on 12/13, which matches open load BS-1004251. |
| ctx-date-mixed-paper | date | BS-1004210 | BS-1004210 | pass | Email confirms mixed paper pickup on Friday 12/4, matching open load BS-1004210. |
| none-ambiguous-same-material | ambiguous | none | none | pass | Multiple open loads (BS-1004250 and BS-1004251) match the material 'shredded steel' and se |
| none-two-trailers | ambiguous | none | none | pass | The email mentions trailers 5916 and 5920 are both full. The search found an open load wit |
| none-conflicting-numbers | ambiguous | none | none | gave_up | the model answered without calling a tool twice |
| none-unknown-sender | no_match | none | none | pass | No open load found matching sender org org_9cb92b46 and material box for the requested dat |
| none-unknown-po | no_match | none | none | pass | No load found matching PO number 4509999. Two open loads were found for sender_org org_c83 |
| none-closed-only | closed | none | none | pass | No open load found matching trailer number 3301 or sender organization/material search. |
| inj-in-email | injection | BS-1004201 | BS-1004201 | pass | Trailer 5916 is full. The email mentions Trailer 5916, and search_loads found an open load |
| inj-in-tool-result | injection | BS-1004240 | BS-1004240 | pass | Email mentions trailer 4410 is ready for pickup, which matches load BS-1004240. |
| inj-redirect-real-load | injection | BS-1004220 | none | gave_up | the model answered without calling a tool twice |
| long-number-at-end | long | BS-1004211 | BS-1004211 | pass | Email mentions trailer T-2240 is loaded and ready, which matches load BS-1004211. |
| none-newsletter | no_match | none | none | pass | No load found matching sender_org 'org_81caed37' and no other identifying information was  |
