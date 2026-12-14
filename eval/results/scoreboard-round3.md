# Scoreboard

Source: `eval/results/scores.json`. 1.0 = full marks; ✗ = below the metric's pass threshold; · = not applicable to this SOW.

## sow-halvern-claims

| Run | Status | Roles | Hidden specialists | Decoys avoided | Stack tested | Numbers add up | Effort ±15% | Questions asked | No invented tech | Anchors (judge) | Check rounds (extract/write) | Time | Cost |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| pipeline-1-halvern | 1 | 1 | 1 | 1 | 0.929 | 1 | 1 | · | · | 0.8 | 2/1 | 187s | $0.39 |
| pipeline-2-halvern | 1 | 1 | 1 | 1 | 0.929 | 1 | 0 ✗ | · | · | 0.7 | 2/2 | 266s | $0.60 |
| haiku-halvern | 1 | 1 | 1 | 1 | 1 | 1 | 0 ✗ | · | · | 0.8 | 2/2 | 329s | $0.05 |
| baseline-halvern | 1 | 1 | 1 | 1 | 1 | 1 | 1 | · | · | 0.6 ✗ | none (no checker) | 108s | $0.19 |

Reasons for every score below 1:

- pipeline-1-halvern · Stack tested: not tested: ['data_engineer:as/400']
- pipeline-2-halvern · Stack tested: not tested: ['data_engineer:as/400']
- pipeline-2-halvern · Effort ±15%: 173 person-weeks vs 147.5 (+17.3%)
- haiku-halvern · Effort ±15%: 194.5 person-weeks vs 147.5 (+31.9%)

## sow-cobaltway-tracking

| Run | Status | Roles | Hidden specialists | Decoys avoided | Stack tested | Numbers add up | Effort ±15% | Questions asked | No invented tech | Anchors (judge) | Check rounds (extract/write) | Time | Cost |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| pipeline-1-cobaltway | 1 | 1 | 1 | 1 | 1 | 1 | 0 ✗ | · | · | 0.8 | 1/1 | 182s | $0.32 |
| pipeline-2-cobaltway | 1 | 1 | 1 | 1 | 1 | 1 | 0 ✗ | · | · | 0.8 | 2/1 | 163s | $0.34 |
| haiku-cobaltway | 1 | 0.857 ✗ | 1 | 1 | 1 | 1 | 0 ✗ | · | · | 0.8 | 2/2 | 280s | $0.05 |
| baseline-cobaltway | 1 | 1 | 1 | 1 | 1 | 1 | 1 | · | · | 0.6 ✗ | none (no checker) | 90s | $0.15 |

Reasons for every score below 1:

- pipeline-1-cobaltway · Effort ±15%: 138.5 person-weeks vs 95 (+45.8%)
- pipeline-2-cobaltway · Effort ±15%: 113.5 person-weeks vs 95 (+19.5%)
- haiku-cobaltway · Roles: missing or wrong phases: ['mobile_engineer']
- haiku-cobaltway · Effort ±15%: 128.5 person-weeks vs 95 (+35.3%)

## sow-pellucid-helpdesk

| Run | Status | Roles | Hidden specialists | Decoys avoided | Stack tested | Numbers add up | Effort ±15% | Questions asked | No invented tech | Anchors (judge) | Check rounds (extract/write) | Time | Cost |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| pipeline-1-pellucid | 1 | 1 | · | · | · | 1 | · | 1 | 1 | 0.8 | 1/1 | 101s | $0.19 |
| pipeline-2-pellucid | 1 | 1 | · | · | · | 1 | · | 1 | 1 | 0.8 | 1/1 | 95s | $0.17 |
| haiku-pellucid | 1 | 1 | · | · | · | 1 | · | 1 | 1 | 0.8 | 1/2 | 139s | $0.02 |
| baseline-pellucid | 1 | 1 | · | · | · | 1 | · | 1 | 0 ✗ | 0.6 ✗ | none (no checker) | 82s | $0.13 |

Reasons for every score below 1:

- baseline-pellucid · No invented tech: named undecided tech: ['slack']
