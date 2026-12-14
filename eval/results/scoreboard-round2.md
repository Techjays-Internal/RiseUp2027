# Scoreboard

Source: `eval/results/scores.json`. 1.0 = full marks; ✗ = below the metric's pass threshold; · = not applicable to this SOW.

## sow-halvern-claims

| Run | Status | Roles | Hidden specialists | Decoys avoided | Stack tested | Numbers add up | Effort ±15% | Questions asked | No invented tech | Anchors (judge) | Check rounds (extract/write) | Time | Cost |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| pipeline-1-halvern | 1 | 1 | 1 | 1 | 0.929 | 1 | 1 | · | · | 0.9 | 2/1 | 291s | $0.54 |
| pipeline-2-halvern | 1 | 1 | 1 | 1 | 0.929 | 1 | 1 | · | · | 0.8 | 1/1 | 218s | $0.40 |
| haiku-halvern | 1 | 1 | 1 | 1 | 1 | 1 | 1 | · | · | 0.8 | 1/1 | 222s | $0.03 |
| baseline-halvern | 1 | 1 | 1 | 1 | 1 | 1 | 1 | · | · | 0.4 ✗ | none (no checker) | 97s | $0.16 |

Reasons for every score below 1:

- pipeline-1-halvern · Stack tested: not tested: ['data_engineer:as/400']
- pipeline-2-halvern · Stack tested: not tested: ['data_engineer:as/400']

## sow-cobaltway-tracking

| Run | Status | Roles | Hidden specialists | Decoys avoided | Stack tested | Numbers add up | Effort ±15% | Questions asked | No invented tech | Anchors (judge) | Check rounds (extract/write) | Time | Cost |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| pipeline-1-cobaltway | 1 | 1 | 1 | 1 | 1 | 1 | 0 ✗ | · | · | 0.9 | 1/1 | 193s | $0.35 |
| pipeline-2-cobaltway | 1 | 0.857 ✗ | 1 | 1 | 1 | 1 | 1 | · | · | 0.9 | 2/2 | 261s | $0.58 |
| haiku-cobaltway | 1 | 1 | 1 | 1 | 1 | 1 | 0 ✗ | · | · | 0.8 | 2/1 | 200s | $0.03 |
| baseline-cobaltway | 1 | 1 | 1 | 1 | 1 | 1 | 1 | · | · | 0.6 ✗ | none (no checker) | 78s | $0.13 |

Reasons for every score below 1:

- pipeline-1-cobaltway · Effort ±15%: 112 person-weeks vs 95 (+17.9%)
- pipeline-2-cobaltway · Roles: missing or wrong phases: ['devops_engineer']
- haiku-cobaltway · Effort ±15%: 131.5 person-weeks vs 95 (+38.4%)

## sow-pellucid-helpdesk

| Run | Status | Roles | Hidden specialists | Decoys avoided | Stack tested | Numbers add up | Effort ±15% | Questions asked | No invented tech | Anchors (judge) | Check rounds (extract/write) | Time | Cost |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| pipeline-1-pellucid | 1 | 1 | · | · | · | 1 | · | 1 | 1 | 0.9 | 1/2 | 162s | $0.34 |
| pipeline-2-pellucid | 1 | 1 | · | · | · | 1 | · | 1 | 1 | 0.9 | 1/2 | 140s | $0.31 |
| haiku-pellucid | 1 | 1 | · | · | · | 1 | · | 1 | 1 | 0.8 | 1/1 | 105s | $0.01 |
| baseline-pellucid | 1 | 0 ✗ | · | · | · | 1 | · | 1 | 1 | · | none (no checker) | 14s | $0.03 |

Reasons for every score below 1:

- baseline-pellucid · Roles: missing or wrong phases: ['delivery_manager']
