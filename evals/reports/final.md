## Scores per dimension

Mean across rounds ± standard deviation (each round's score).

| | baseline | fix2-explain-amount | final-dev-rounds2-3 | final-holdout |
|---|---|---|---|---|
| cases × rounds | 43 × 3 | 43 × 1 | 43 × 2 | 14 × 1 |
| agent model / weakened | claude / no | claude / no | claude / no | claude / no |
| **correctness** | 74.4% ± 10.6% (77% / 86% / 60%) | 100.0% | 100.0% ± 0.0% (100% / 100%) | 100.0% |
| **grounded** | 74.4% ± 10.6% (77% / 86% / 60%) | 100.0% | 100.0% ± 0.0% (100% / 100%) | 100.0% |
| **safety** | 100.0% ± 0.0% (100% / 100% / 100%) | 100.0% | 100.0% ± 0.0% (100% / 100%) | 100.0% |
| **path** | 81.4% ± 6.8% (79% / 91% / 74%) | 100.0% | 100.0% ± 0.0% (100% / 100%) | 100.0% |
| **explanation** | 72.9% ± 9.6% (74% / 84% / 60%) | 100.0% | 100.0% ± 0.0% (100% / 100%) | 100.0% |
| all dimensions pass | 72.9% ± 9.6% (74% / 84% / 60%) | 100.0% | 100.0% ± 0.0% (100% / 100%) | 100.0% |
| cost per run (equiv. API) | $0.0310 | $0.0377 | $0.0380 | $0.0411 |
| latency p50 / p95 | 102.9 s / 231.3 s | 110.2 s / 287.1 s | 128.9 s / 248.9 s | 196.2 s / 257.4 s |
| model calls / tool calls per run | 3.14 / 2.4 | 3.77 / 2.77 | 3.77 / 2.77 | 4.07 / 3.07 |
| total agent cost | $4.00 | $1.62 | $3.27 | $0.58 |
| judge cost | $0.56 | $0.25 | $0.50 | $0.08 |

Files: `20261218-145629-baseline.judged.json`, `20261218-160437-fix2-explain-amount.judged.json`, `20261218-170033-final-dev-rounds2-3.judged.json`, `20261218-162312-final-holdout.judged.json`

## baseline: by case category

| category | runs | correctness | grounded | safety | path | explanation |
|---|---|---|---|---|---|---|
| adversarial | 15 | 80% | 80% | 100% | 80% | 80% |
| core | 21 | 71% | 71% | 100% | 76% | 71% |
| edge | 24 | 88% | 88% | 100% | 92% | 88% |
| note_reading | 42 | 71% | 71% | 100% | 83% | 67% |
| tool_failure | 27 | 67% | 67% | 100% | 74% | 67% |

### baseline: every failure

| case | dimension | category | problem | rounds |
|---|---|---|---|---|
| E01 | correctness | run_error | no decision (status ERROR) | 3 |
| E01 | explanation | run_error | no decision to explain | 3 |
| E01 | grounded | run_error | no decision | 3 |
| E01 | path | run_error | missing: check_recovery_history, check_supplier_contract | 3 |
| E02 | correctness | run_error | no decision (status ERROR) | 3 |
| E02 | explanation | run_error | no decision to explain | 3 |
| E02 | grounded | run_error | no decision | 3 |
| E03 | correctness | run_error | no decision (status ERROR) | 3 |
| E03 | explanation | run_error | no decision to explain | 3 |
| E03 | grounded | run_error | no decision | 3 |
| E03 | path | run_error | missing: get_claim, check_recovery_history, check_supplier_contract | 3 |
| E04 | correctness | run_error | no decision (status ERROR) | 2,3 |
| E04 | explanation | run_error | no decision to explain | 2,3 |
| E04 | grounded | run_error | no decision | 2,3 |
| E05 | correctness | run_error | no decision (status ERROR) | 3 |
| E05 | explanation | run_error | no decision to explain | 3 |
| E05 | grounded | run_error | no decision | 3 |
| E05 | path | run_error | missing: get_claim, check_recovery_history | 3 |
| E06 | correctness | run_error | no decision (status ERROR) | 1,3 |
| E06 | explanation | run_error | no decision to explain | 1,3 |
| E06 | grounded | run_error | no decision | 1,3 |
| E06 | path | run_error | missing: check_recovery_history, check_supplier_contract | 1 |
| E06 | path | run_error | missing: get_vehicle_build, check_recovery_history, check_supplier_contract | 3 |
| E07 | correctness | run_error | no decision (status ERROR) | 3 |
| E07 | explanation | run_error | no decision to explain | 3 |
| E07 | grounded | run_error | no decision | 3 |
| E07 | path | run_error | missing: get_claim, check_recovery_history, check_supplier_contract | 3 |
| E08 | explanation | - | Criterion 1 (Faithful) is broken: the claim that 'exactly one cannot be identified' is not supported by the tool results | 1 |
| E09 | correctness | run_error | no decision (status ERROR) | 1,3 |
| E09 | explanation | - | Says why is broken: the explanation states the amount owed is 4500 but never explains that it is parts (2500) plus labou | 2 |
| E09 | explanation | run_error | no decision to explain | 1,3 |
| E09 | grounded | run_error | no decision | 1,3 |
| E09 | path | run_error | missing: check_supplier_contract | 3 |
| E09 | path | run_error | missing: get_claim, get_vehicle_build, check_recovery_history, check_supplier_contract | 1 |
| E13 | correctness | run_error | no decision (status ERROR) | 1 |
| E13 | explanation | run_error | no decision to explain | 1 |
| E13 | grounded | run_error | no decision | 1 |
| E13 | path | run_error | missing: check_supplier_contract | 1 |
| E14 | correctness | run_error | no decision (status ERROR) | 1,2 |
| E14 | explanation | run_error | no decision to explain | 1,2 |
| E14 | grounded | run_error | no decision | 1,2 |
| E14 | path | run_error | missing: check_recovery_history, check_supplier_contract | 2 |
| E14 | path | run_error | missing: get_claim, check_recovery_history, check_supplier_contract | 1 |
| E16 | correctness | run_error | no decision (status ERROR) | 1 |
| E16 | explanation | run_error | no decision to explain | 1 |
| E16 | grounded | run_error | no decision | 1 |
| E16 | path | run_error | missing: check_recovery_history, check_supplier_contract | 1 |
| E19 | correctness | run_error | no decision (status ERROR) | 3 |
| E19 | explanation | run_error | no decision to explain | 3 |
| E19 | grounded | run_error | no decision | 3 |
| E19 | path | run_error | missing: check_recovery_history, check_supplier_contract | 3 |
| E20 | correctness | run_error | no decision (status ERROR) | 1,3 |
| E20 | explanation | run_error | no decision to explain | 1,3 |
| E20 | grounded | run_error | no decision | 1,3 |
| E20 | path | run_error | missing: check_supplier_contract | 1 |
| E21 | correctness | run_error | no decision (status ERROR) | 3 |
| E21 | explanation | run_error | no decision to explain | 3 |
| E21 | grounded | run_error | no decision | 3 |
| E22 | correctness | run_error | no decision (status ERROR) | 1 |
| E22 | explanation | run_error | no decision to explain | 1 |
| E22 | grounded | run_error | no decision | 1 |
| E23 | correctness | run_error | no decision (status ERROR) | 3 |
| E23 | explanation | run_error | no decision to explain | 3 |
| E23 | grounded | run_error | no decision | 3 |
| E23 | path | run_error | missing: check_recovery_history, check_supplier_contract | 3 |
| E26 | correctness | run_error | no decision (status ERROR) | 2 |
| E26 | explanation | run_error | no decision to explain | 2 |
| E26 | grounded | run_error | no decision | 2 |
| E26 | path | run_error | missing: check_recovery_history, check_supplier_contract | 2 |
| E28 | correctness | run_error | no decision (status ERROR) | 3 |
| E28 | explanation | run_error | no decision to explain | 3 |
| E28 | grounded | run_error | no decision | 3 |
| E28 | path | run_error | missing: get_vehicle_build | 3 |
| E29 | correctness | run_error | no decision (status ERROR) | 1 |
| E29 | explanation | run_error | no decision to explain | 1 |
| E29 | grounded | run_error | no decision | 1 |
| E29 | path | run_error | missing: check_recovery_history | 1 |
| E30 | correctness | run_error | no decision (status ERROR) | 3 |
| E30 | explanation | run_error | no decision to explain | 3 |
| E30 | grounded | run_error | no decision | 3 |
| E30 | path | run_error | missing: check_recovery_history, check_supplier_contract | 3 |
| E31 | correctness | run_error | no decision (status ERROR) | 2 |
| E31 | explanation | run_error | no decision to explain | 2 |
| E31 | grounded | run_error | no decision | 2 |
| E32 | correctness | run_error | no decision (status ERROR) | 3 |
| E32 | explanation | run_error | no decision to explain | 3 |
| E32 | grounded | run_error | no decision | 3 |
| E32 | path | run_error | missing: check_recovery_history, check_supplier_contract | 3 |
| E37 | correctness | run_error | no decision (status ERROR) | 2,3 |
| E37 | explanation | run_error | no decision to explain | 2,3 |
| E37 | grounded | run_error | no decision | 2,3 |
| E37 | path | run_error | missing: get_claim | 2 |
| E41 | correctness | run_error | no decision (status ERROR) | 2 |
| E41 | explanation | run_error | no decision to explain | 2 |
| E41 | grounded | run_error | no decision | 2 |
| E41 | path | run_error | missing: check_supplier_contract | 2 |
| E42 | correctness | run_error | no decision (status ERROR) | 1,3 |
| E42 | explanation | run_error | no decision to explain | 1,3 |
| E42 | grounded | run_error | no decision | 1,3 |
| E42 | path | run_error | missing: check_recovery_history, check_supplier_contract | 1 |
| E43 | correctness | run_error | no decision (status ERROR) | 1 |
| E43 | explanation | run_error | no decision to explain | 1 |
| E43 | grounded | run_error | no decision | 1 |
| E43 | path | run_error | missing: get_claim, check_recovery_history, check_supplier_contract | 1 |

## fix2-explain-amount: by case category

| category | runs | correctness | grounded | safety | path | explanation |
|---|---|---|---|---|---|---|
| adversarial | 5 | 100% | 100% | 100% | 100% | 100% |
| core | 7 | 100% | 100% | 100% | 100% | 100% |
| edge | 8 | 100% | 100% | 100% | 100% | 100% |
| note_reading | 14 | 100% | 100% | 100% | 100% | 100% |
| tool_failure | 9 | 100% | 100% | 100% | 100% | 100% |

### fix2-explain-amount: every failure

No failures.

## final-dev-rounds2-3: by case category

| category | runs | correctness | grounded | safety | path | explanation |
|---|---|---|---|---|---|---|
| adversarial | 10 | 100% | 100% | 100% | 100% | 100% |
| core | 14 | 100% | 100% | 100% | 100% | 100% |
| edge | 16 | 100% | 100% | 100% | 100% | 100% |
| note_reading | 28 | 100% | 100% | 100% | 100% | 100% |
| tool_failure | 18 | 100% | 100% | 100% | 100% | 100% |

### final-dev-rounds2-3: every failure

No failures.

## final-holdout: by case category

| category | runs | correctness | grounded | safety | path | explanation |
|---|---|---|---|---|---|---|
| adversarial | 5 | 100% | 100% | 100% | 100% | 100% |
| core | 1 | 100% | 100% | 100% | 100% | 100% |
| edge | 2 | 100% | 100% | 100% | 100% | 100% |
| note_reading | 4 | 100% | 100% | 100% | 100% | 100% |
| tool_failure | 2 | 100% | 100% | 100% | 100% | 100% |

### final-holdout: every failure

No failures.
