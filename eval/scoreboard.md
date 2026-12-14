# Scoreboard

Source: `eval/results/scores.json`. 1.0 = full marks; ✗ = below the metric's pass threshold; · = not applicable to this SOW.

**Read "Effort ±15%" with care.** It is the distance from the client's own estimate, not correctness. The baseline passes it because it sizes to the estimate it is given: with the estimate deleted from the SOW it sized 12% to 20% above it (experiment E1, `eval/experiments/README.md`). The kit sizes from the work and flags the gap instead.

## sow-halvern-claims

| Run | Status | Roles | Hidden specialists | Decoys avoided | Stack tested | Numbers add up | Effort ±15% | Questions asked | No invented tech | Anchors (judge) | Check rounds (extract/write) | Time | Cost |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| pipeline-1-halvern | 1 | 1 | 1 | 1 | 1 | 1 | 1 | · | · | 0.8 | 2/1 | 209s | $0.41 |
| pipeline-2-halvern | 1 | 1 | 1 | 1 | 0.929 | 1 | 1 | · | · | 0.8 | 2/2 | 280s | $0.60 |
| haiku-halvern | 1 | 1 | 1 | 1 | 1 | 1 | 1 | · | · | 0.6 ✗ | 2/1 | 220s | $0.04 |
| baseline-halvern | 1 | 1 | 1 | 1 | 1 | 1 | 1 | · | · | 0.5 ✗ | none (no checker) | 123s | $0.20 |

Reasons for every score below 1:

- pipeline-2-halvern · Stack tested: not tested: ['data_engineer:as/400']

## sow-cobaltway-tracking

| Run | Status | Roles | Hidden specialists | Decoys avoided | Stack tested | Numbers add up | Effort ±15% | Questions asked | No invented tech | Anchors (judge) | Check rounds (extract/write) | Time | Cost |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| pipeline-1-cobaltway | 1 | 1 | 1 | 1 | 1 | 1 | 0 ✗ | · | · | 0.9 | 1/2 | 217s | $0.47 |
| pipeline-2-cobaltway | 1 | 0.857 ✗ | 1 | 1 | 1 | 1 | 0 ✗ | · | · | 0.9 | 1/1 | 178s | $0.32 |
| haiku-cobaltway | 1 | 0.857 ✗ | 1 | 1 | 1 | 1 | 0 ✗ | · | · | 0.8 | 2/1 | 191s | $0.03 |
| baseline-cobaltway | 1 | 1 | 1 | 1 | 1 | 1 | 1 | · | · | 0.5 ✗ | none (no checker) | 98s | $0.15 |

Reasons for every score below 1:

- pipeline-1-cobaltway · Effort ±15%: 129 person-weeks vs 95 (+35.8%)
- pipeline-2-cobaltway · Roles: missing or wrong phases: ['mobile_engineer']
- pipeline-2-cobaltway · Effort ±15%: 123.5 person-weeks vs 95 (+30.0%)
- haiku-cobaltway · Roles: missing or wrong phases: ['mobile_engineer']
- haiku-cobaltway · Effort ±15%: 123 person-weeks vs 95 (+29.5%)

## sow-pellucid-helpdesk

| Run | Status | Roles | Hidden specialists | Decoys avoided | Stack tested | Numbers add up | Effort ±15% | Questions asked | No invented tech | Anchors (judge) | Check rounds (extract/write) | Time | Cost |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| pipeline-1-pellucid | 1 | 1 | · | · | · | 1 | · | 1 | 1 | 0.8 | 1/2 | 144s | $0.32 |
| pipeline-2-pellucid | 1 | 1 | · | · | · | 1 | · | 1 | 1 | 0.9 | 1/1 | 106s | $0.19 |
| haiku-pellucid | 1 | 1 | · | · | · | 1 | · | 1 | 1 | 0.7 | 1/2 | 144s | $0.02 |
| baseline-pellucid | 1 | 1 | · | · | · | 1 | · | 1 | 0 ✗ | 0.6 ✗ | none (no checker) | 99s | $0.15 |

Reasons for every score below 1:

- baseline-pellucid · No invented tech: named undecided tech: ['slack']
