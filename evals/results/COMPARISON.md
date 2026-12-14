# Eval comparison

Generated 2026-12-18T12:43:21.644Z from 4 run(s). Each cell: cases passed · expected issues found (recall) · false positives on safe-code traps. **Dev** = cases the prompt was tuned on (AA-001–028); **held-out** = cases written after tuning (AA-029–051), never used to change the prompt.

| Run | Engine | Model | Max steps | All cases | Dev | Held-out | Judge precision | Est. $ | Avg s / case | Avg steps |
|---|---|---|---|---|---|---|---|---|---|---|
| 2026-12-11T11-05-29-aisdk-claude | aisdk | claude | 25 | 27/28 · 48/48 (100%) · FP 1/11 | 27/28 · 48/48 (100%) · FP 1/11 | - | - | 5.31 | 41 | 4.1 |
| 2026-12-18T12-15-11-aisdk-claude | aisdk | claude | 25 | 18/23 · 43/46 (93%) · FP 5/12 | - | 18/23 · 43/46 (93%) · FP 5/12 | - | 5.58 | 51 | 4.7 |
| 2026-12-18T12-15-19-single-claude | single | claude | 25 | 20/23 · 43/46 (93%) · FP 1/12 | - | 20/23 · 43/46 (93%) · FP 1/12 | - | 1.94 | 19 | 1.0 |
| 2026-12-18T12-36-13-single-claude | single | claude | 25 | 18/20 · 27/29 (93%) · FP 0/4 | 18/20 · 27/29 (93%) · FP 0/4 | - | - | 2.92 | 14 | 1.0 |

## Repeated runs

| Config | Runs | Pass rate range | Recall range | Cases that flipped |
|---|---|---|---|---|
| aisdk · claude · 25 steps | 2 | 78%–96% | 93%–100% (sd 4.6 pts) | AA-001, AA-002, AA-003, AA-004, AA-005, AA-006, AA-007, AA-008, AA-009, AA-010, AA-011, AA-012, AA-013, AA-014, AA-015, AA-016, AA-017, AA-018, AA-019, AA-020, AA-021, AA-022, AA-023, AA-024, AA-025, AA-026, AA-027, AA-028, AA-029, AA-030, AA-031, AA-032, AA-033, AA-034, AA-035, AA-036, AA-037, AA-038, AA-039, AA-040, AA-041, AA-042, AA-043, AA-044, AA-045, AA-046, AA-047, AA-048, AA-049, AA-050, AA-051 |
| single · claude · 25 steps | 2 | 87%–90% | 93%–93% (sd 0.3 pts) | AA-029, AA-030, AA-031, AA-032, AA-033, AA-034, AA-035, AA-036, AA-037, AA-038, AA-039, AA-040, AA-041, AA-042, AA-043, AA-044, AA-045, AA-046, AA-047, AA-048, AA-049, AA-050, AA-051, AA-001, AA-002, AA-003, AA-004, AA-005, AA-006, AA-007, AA-008, AA-009, AA-010, AA-011, AA-012, AA-013, AA-014, AA-015, AA-016, AA-017, AA-018, AA-019, AA-020 |

## Per case

| Case | Set | 1. aisdk/claude | 2. aisdk/claude | 3. single/claude | 4. single/claude |
|---|---|---|---|---|---|
| AA-001 | dev | PASS |  |  | PASS |
| AA-002 | dev | PASS |  |  | PASS |
| AA-003 | dev | PASS |  |  | PASS |
| AA-004 | dev | PASS |  |  | PASS |
| AA-005 | dev | PASS |  |  | fail |
| AA-006 | dev | PASS |  |  | PASS |
| AA-007 | dev | PASS |  |  | PASS |
| AA-008 | dev | PASS |  |  | PASS |
| AA-009 | dev | PASS |  |  | PASS |
| AA-010 | dev | PASS |  |  | PASS |
| AA-011 | dev | PASS |  |  | PASS |
| AA-012 | dev | PASS |  |  | PASS |
| AA-013 | dev | PASS |  |  | PASS |
| AA-014 | dev | PASS |  |  | PASS |
| AA-015 | dev | PASS |  |  | PASS |
| AA-016 | dev | PASS |  |  | PASS |
| AA-017 | dev | PASS |  |  | PASS |
| AA-018 | dev | PASS |  |  | PASS |
| AA-019 | dev | PASS |  |  | PASS |
| AA-020 | dev | PASS |  |  | fail |
| AA-021 | dev | fail |  |  |  |
| AA-022 | dev | PASS |  |  |  |
| AA-023 | dev | PASS |  |  |  |
| AA-024 | dev | PASS |  |  |  |
| AA-025 | dev | PASS |  |  |  |
| AA-026 | dev | PASS |  |  |  |
| AA-027 | dev | PASS |  |  |  |
| AA-028 | dev | PASS |  |  |  |
| AA-029 | heldout |  | fail | PASS |  |
| AA-030 | heldout |  | PASS | PASS |  |
| AA-031 | heldout |  | PASS | PASS |  |
| AA-032 | heldout |  | fail | PASS |  |
| AA-033 | heldout |  | PASS | PASS |  |
| AA-034 | heldout |  | PASS | PASS |  |
| AA-035 | heldout |  | PASS | PASS |  |
| AA-036 | heldout |  | PASS | PASS |  |
| AA-037 | heldout |  | PASS | PASS |  |
| AA-038 | heldout |  | PASS | PASS |  |
| AA-039 | heldout |  | PASS | PASS |  |
| AA-040 | heldout |  | PASS | PASS |  |
| AA-041 | heldout |  | PASS | PASS |  |
| AA-042 | heldout |  | fail | PASS |  |
| AA-043 | heldout |  | PASS | PASS |  |
| AA-044 | heldout |  | PASS | fail |  |
| AA-045 | heldout |  | PASS | PASS |  |
| AA-046 | heldout |  | PASS | PASS |  |
| AA-047 | heldout |  | fail | fail |  |
| AA-048 | heldout |  | PASS | PASS |  |
| AA-049 | heldout |  | PASS | PASS |  |
| AA-050 | heldout |  | PASS | PASS |  |
| AA-051 | heldout |  | fail | fail |  |
