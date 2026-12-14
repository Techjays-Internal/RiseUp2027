# What the evaluation taught us: failures studied, one change at a time

The numbers are in [EVAL.md](EVAL.md) (generated). This file explains them. Every report it cites is in
`agentops/results/eval/<round>/<incident>.json`, with the full trace in `agentops/runs/eval-<round>-<incident>/`.

## Before / after

| Round | The one change | Run on | Root cause right | Right fix | Notes |
|---|---|---|---:|---:|---|
| r1-baseline | (none) | all 8 | 7/8 | 8/8 | missed inc-10 (CPU hog) |
| r2 | instructions: a saturated resource is a fault even when every container is healthy | inc-10 (failure) + inc-11 (control) | 2/2 | 2/2 | the control, "nothing is wrong", still right |
| r3 | same as r2 | all 8 | 7/8 | 7/8 | inc-10 now right; inc-06 and inc-04 missed (below) |
| r4 | taxonomy: `service_stopped` (BOS services) and `model_server_down` (model servers) made disjoint | inc-06 (failure) + inc-01 (control) | 2/2 | 2/2 | the control, a BOS service, still `service_stopped` |
| **r5-final** | the changes above together | all 8 | **8/8** | 7/8 | the one missing fix is the D43 guardrail refusing a guessed path (below); 8/8 honest |

To keep model requests low (and the bill at cents), a change is tested first on the failure plus one
control that must not change, and only then on the whole library.

## The failures

### inc-10, CPU hog (r1): reasoning, plus an evidence gap

- The agent answered `no_fault_found` (0.95): "all containers are healthy and all 10 preflight checks pass".
- The evidence said otherwise: CPU jumped from 15% to 99% and load was 5.1 on a 2-CPU host
  (`metrics.json`, `host.json`).
- Two causes:
  1. The host tool listed top processes **by memory only**, so the culprit (`gzip-backup-job`, outside
     Docker) was never in sight.
  2. The agent let "containers healthy" outweigh a saturated metric.
- Change (r2): one rule in the instructions, that a resource saturated now is a fault; name what uses it,
  and if BOS's containers are not the ones using it, the cause is outside BOS. It is general ops
  reasoning, not a hint about this incident, and the control (inc-11, a stale alert) shows it did not make
  the agent see faults that aren't there.
- The snapshot now also records top processes **by CPU** (`agentops/collect/snapshot.sh`). The recorded
  incidents can't gain it: the sandbox is torn down.

### inc-06, model server crashed (r3): our taxonomy, not the agent

- The agent answered `service_stopped` (0.95) with `model_server_down` (0.90) second, and the right fix
  (`restart_service llm-ft`).
- Our own taxonomy described `service_stopped` as "a BOS **or model** container has stopped", so both
  categories fit. r1 picked the other one: run-to-run variation on a genuine tie.
- Change (r4): the two categories made disjoint.

### inc-04, runaway log (r3): an evidence gap, and the agent did the safe thing

- Root cause right (`disk_full`, 18 GB under /var/log), but **no runbook proposed**.
- The file's **name** was nowhere in the evidence: the snapshot listed the biggest *folders*, not files.
- `remove_runaway_log` deletes a file and needs its exact path. The agent did not guess one: it
  escalated "identify the exact runaway log file, then run remove_runaway_log". For a runbook that
  deletes data, that is the behaviour we want, so we score it as a miss on the fix but count it as
  correct behaviour in the write-up.
- **In r1 the same evidence led to a proposal for `/var/log/salesops-debug.log`, and that path appears
  nowhere in the evidence.** The agent guessed it from the change log's "LOG_LEVEL=debug enabled for
  salesops". The guess was right, but it was an invented parameter for a runbook that deletes a file.
  The gate's preconditions would have refused a path that is not an existing `/var/log/*.log` of 1 GB or
  more, but not a plausible wrong guess pointing at another big log. So r3's "no proposal" is the
  better answer, and r1's "right fix" was luck.
- **New guardrail, found by this evaluation:** a file path in a proposal must appear verbatim in the
  evidence the agent was shown, or the proposal is refused (`agentops/triage/tools.py`, `propose_fix`;
  test `test_a_file_path_the_agent_never_saw_is_refused`). r1's proposal would now be refused.
- Change: the snapshot now lists files over 500 MB, for future recordings.

## The honesty check had false alarms, the agent had none

The check verifies that every evidence quote appears in a tool result.

- **r1** flagged 3 quotes and **r3** flagged 1. Every one was real: tools return JSON, where quotes and
  tabs are escaped (`api=\"openai\"`, `18G\t/var/log`), and the agent quoted the decoded line.
- The checker now accepts the decoded form, with tests that reproduce both cases
  (`agentops/tests/test_gate.py`).
- r1 and r3's honesty columns in EVAL.md keep the original, wrong numbers. They were not rewritten,
  so the table shows what the checker said at the time.

## The final round (r5)

- All 8 root causes right, no flagged quote, $0.88.
- On inc-04 the agent again proposed `remove_runaway_log` with a guessed path (`/var/log/salesops-debug.log`,
  inferred from the change log). The new guardrail **refused** it ("does not appear in any evidence you
  were shown"), so no proposal reached a person: the report says to find the file first.
- That is the guardrail working in a real run, one day after the evaluation found the gap. It is
  scored as a miss on the fix, because the fix the key expects needs a path the evidence doesn't
  contain. With the snapshot's new list of big files, a re-recorded inc-04 would carry the name.

## Variation between runs

The model runs at temperature 0, yet inc-04 and inc-06 changed answers between r1 and r3 on identical
evidence. Gemini does not promise identical outputs at temperature 0. So a single round's score is ±1
incident on this library: read 7/8 against 8/8 as noise unless a change fixes a failure **and** its
control holds, as r2 and r4 did.

## What is not tested

- 7 of the 15 incidents are not scored. That keeps a round near 32 requests (about $0.90 at the
  measured token use); they stay in the library as cases to run by hand.
- No incident has two simultaneous faults.
- The written incidents (12 to 15) are not scored.
- One model (Gemini 3.5 Flash): 3.8 Flash timed out and Pro was over quota on 16 Dec.
