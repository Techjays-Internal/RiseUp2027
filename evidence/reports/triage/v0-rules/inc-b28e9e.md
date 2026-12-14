# Triage report: inc-b28e9e

- **Alert:** `disk_filling` (medium) on `host` in `bos-dev` at 2026-12-14T13:54:00Z
- **Summary:** /var/lib/docker at 91% and projected full in ~3h
- **Agent:** rules baseline (no LLM) | status `ok` | 29 tool calls, 0 LLM calls, 0.0s

## Hypotheses (best first)

### 1. `debug_log_flood` (confidence 0.95)

Debug logging was switched on (usually by a deploy) and logs are filling the disk.

Evidence:
- `metric:log_lines_per_min{service=brain}`: metric:log_lines_per_min{service=brain}: first=30 last=9500.0 max=9500.0 (lines/min)
- `metric:disk_used_percent{mount=/var/lib/docker}`: metric:disk_used_percent{mount=/var/lib/docker}: first=58 last=91.0 max=91.0 (percent)
- `alert`: ALERT disk_filling: /var/lib/docker at 91% and projected full in ~3h

- **Would confirm:** re-run the check that produced the cited evidence and confirm it still holds
- **Rules out:** the cited signal is absent or started after the symptom

## Proposed fix (NOT executed: needs human approval)

`rotate_logs` {'service': 'brain'}

Rationale: top hypothesis debug_log_flood

## Gate

- proposal `(gate accepted; dry run ok)`: status **pending**
- dry run: would archive current logs of brain
- next: `python3 -m bosops approve (gate accepted; dry run ok) --as <your-name>` then `python3 -m bosops execute (gate accepted; dry run ok)`

## Answer key (evaluation only)

Truth: `debug_log_flood`. Top-1 CORRECT.

