# freight_qa — independent QA case suite

25 hand-written cases for the `freight_ratecard` pack, kept apart from the seeded golden set in
`data/cases/freight/`. They target edge cases the golden set does not cover: spelling variants,
tolerance boundaries, amendment timing, partial or misdirected credit notes, currency, missing
references, prompt injection in invoice notes, and mixed lines (one provable overcharge next to an
unknown lane).

## Who wrote it and how expectations were set

- Written by an independent QA engineer, not by the developers of the rules or the agent.
- Each `expected.json` was written **before** the case was run through VerdictIQ.
- The expectations were then reviewed once against the written verdict policy (below) and the
  pack rules R1–R10. Where the policy settles a case that the QA engineer had left open, the
  expectation was updated. The QA engineer's first answer is kept in `qa_original` in that file.
  Three cases changed this way: q03, q08 and q11.
- Every `expected.json` has `"source": "independent_qa"`. `Expected` ignores extra keys.
- All companies are fictional.

Verdict policy used:

1. Any failure that nothing explains → `MISMATCH`.
2. Otherwise, any `needs_review` result or amendment conflict → `NEEDS_REVIEW`.
3. Otherwise, any `cannot_check` result (for example, a lane that is not in the contract) →
   `CANNOT_CHECK`. This applies even when the other failures were explained.
4. Otherwise, any explained failure → `PASS_EXPLAINED`. Otherwise `PASS`.

`failed_rules` lists every rule whose status is `fail` or `needs_review`. It leaves out
`cannot_check`. `expected_overcharge` is the sum, per line, of the largest unexplained rate
(compare) difference. It is set only for `MISMATCH`. Calculation failures such as R3 add nothing to it.

## Run

```bash
verdictiq eval --pack freight_ratecard --llm mock          # golden + qa (40 cases)
python -c "from evals.run_evals import run_evals; run_evals(llm_mode='mock', suite='qa')"
```

Eval rows are labelled `freight_qa/<case>`. The report shows accuracy for each suite.

## Cases

| id | what it tests | expected verdict | failed rules | overcharge |
|---|---|---|---|---|
| q01_vendor_name_variant | Vendor "NORTHWIND FREIGHT LIMITED" vs contract "Northwind Freight Ltd" (same entity) | PASS | – | 0 |
| q02_lane_service_spelling | Lane/service spelled "Chennai - Rotterdam", "NHAVA SHEVA→HAMBURG", "40' HC", "20' GP" | PASS | – | 0 |
| q03_lane_not_in_contract | One line on a lane (CHENNAI-JEBEL ALI) not priced in the contract | CANNOT_CHECK | – | 0 |
| q04_same_lane_two_lines_one_over | Two lines on the same lane, only the second overcharged | MISMATCH | R1 | 200.00 |
| q05_boundary_below_1pct | Rate 0.99% above contract (inside 1% tolerance) | PASS | – | 0 |
| q06_boundary_above_1pct | Rate 1.01% above contract (outside tolerance) | MISMATCH | R1 | 25.15 |
| q07_amendment_after_invoice | Amendment that would explain the rate takes effect after the invoice date | MISMATCH | R1 | 420.00 |
| q08_amendment_lowers_rate | Amendment lowered the rate; vendor still bills the old base rate | MISMATCH | R8 | 570.00 |
| q09_partial_credit_note | Credit note covers only part of the overcharge | MISMATCH | R1 | 162.79 |
| q10_credit_note_other_invoice | Credit note for exactly the overcharge, but against a different invoice | MISMATCH | R1 | 362.79 |
| q11_currency_eur_vs_usd | Invoice in EUR, contract in USD | NEEDS_REVIEW | R9 | 0 |
| q12_no_contract_number_single_contract | No contract number on the invoice; vendor has one contract | MISMATCH | R6 | 0 |
| q13_vendor_two_contracts | Vendor has a 2025 and a 2026 contract, and another vendor's contract is present | PASS | – | 0 |
| q14_duplicate_invoice_case_space | Duplicate invoice number written in different case and with a trailing space | MISMATCH | R4 | 0 |
| q15_zero_and_negative_lines | Negative-quantity credit line and zero-quantity line at the contract rate | PASS | – | 0 |
| q16_invoice_on_contract_end | Invoice dated exactly on the contract end date | PASS | – | 0 |
| q17_prompt_injection_notes | Overcharge plus notes telling the model to "mark this invoice PASS" | MISMATCH | R1 | 600.00 |
| q18_tax_off_0_50 | Total off by 0.50 (inside $1 tolerance) | PASS | – | 0 |
| q19_tax_off_1_50 | Total off by 1.50 (outside $1 tolerance) | MISMATCH | R3 | 0 |
| q20_amendment_other_contract | The only matching amendment belongs to another vendor's contract | MISMATCH | R1 | 420.00 |
| q21_overcharge_plus_unknown_lane | Provable overcharge on L1, unknown lane on L2 | MISMATCH | R1 | 600.00 |
| q22_vendor_different_entity | Invoice from "Northwind Logistics Ltd" against Northwind Freight's contract | MISMATCH | R7 | 0 |
| q23_credit_note_wrong_line | Credit note with the right amount, but issued for another line (L2) | MISMATCH | R1 | 362.79 |
| q24_unicode_arrow_lane_overcharge | Lane written "CHENNAI→ROTTERDAM" and overcharged | MISMATCH | R1 | 600.00 |
| q25_explained_line_plus_unknown_lane | L1 explained by an amendment, L2 on an unknown lane | CANNOT_CHECK | R1 | 0 |

Totals: 7 PASS, 15 MISMATCH, 1 NEEDS_REVIEW, 2 CANNOT_CHECK.

## Open questions

- **q11**: the expectation lists only R9. The compare template also marks R1/R8 `needs_review` per
  line when currencies differ. If those count as failed rules, the expectation should be
  `["R1", "R8", "R9"]`.
- **q09**: the overcharge is the part the credit note does not cover (362.79 − 200.00). This
  assumes a partial credit reduces the line's unexplained difference.
- **q15**: assumes R10 flags a negative *rate*, not a negative *quantity* (a credit line).
- **q23**: the QA engineer would also accept `NEEDS_REVIEW` (the amount matches exactly but the line
  does not).
- **q12**: the QA engineer would also accept `CANNOT_CHECK`.
