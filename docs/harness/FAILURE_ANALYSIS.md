# Failure analysis of Telltale's own agent (H03-T01)

**What ran.** The scanner (Telltale's own agent) ran in instrument mode over:
- the **25 golden repos** (`fixtures/repos/*` and M14's `extended/*`);
- the **4 demo targets** (`fixtures/targets/*/src`).

Settings: live **Claude Code** naming, planning and parse mapping (`claude-code/sonnet`, headless). Each run worked on a throwaway git copy, with Telltale tracing itself. Spend was checked against a $5 ledger (`evals/data/h03/spend.jsonl`; DECISIONS.md H03 Q2).

**Profiles.** Each repo ran twice:
- *before* = the H03 guards switched off through config: no retries, no schema repair, no caps, no loop guard, no self-sensors, injection `flag_only`;
- *after* = the H03 defaults.

The structural fixes below (typed clean failures, actionable stops, the verify fix) are code, so they are present in both profiles. Their before/after comes from the first run on the pre-fix code.

**Where a stop names its own fix.** When a run stops with "no entry point" and names a candidate, the runner acts on the stop's `next_action` and re-runs once with `--entry`, as a user would (M14-D17).

Re-run:
```bash
uv run python -m telltale_evals.h03_golden run --profile before
uv run python -m telltale_evals.h03_golden run --profile after
uv run python -m telltale_evals.h03_golden cases --profile before   # fault cases, offline
uv run python -m telltale_evals.h03_golden cases --profile after
uv run python -m telltale_evals.h03_golden inject-live              # the injection case, live
uv run python -m telltale_evals.h03_golden report                   # summary.json
```

## Categories

Every failure gets **exactly one** category (`scanner/src/telltale_scanner/harness/failures.py`; test `H03-T01-G1`: the counts add up). A failure the harness recovered from (a retried error, a repaired reply, a fix-loop attempt a later attempt fixed, a stop resolved by its `next_action`) is still counted, marked *recovered*. A consequence is not counted twice: an endpoint that got a rule name because its model call failed belongs to that call's failure.

| Category | Meaning | Playbook (week 2) |
|---|---|---|
| wrong tool or node path | the graph took a path that cannot finish (plan error, crashed run) | wrong tool |
| no entry point (needs --entry) | no place for `init()`; the run stops and names the candidates (by design, M08-T01-B2) | gave up early |
| hallucinated or invalid endpoint name | the model's answer for an endpoint was rejected (bad format, unknown ID, low confidence), or it followed injected text | hallucinated |
| discovery miss | a ground-truth endpoint was not found | gave up early |
| patch fails to apply | the patch node failed (killed git, malformed data) | bad arguments |
| verify fails (tests or smoke) | a patched tree failed verify, or verify itself failed | bad arguments |
| LLM timeout or error | timeout, transient 429/5xx/529, auth, killed `claude -p`, CLI missing | tool error |
| malformed LLM output | empty or schema-invalid reply | bad arguments |
| budget or cap hit | the cost cap, step cap or naming budget stopped work | gave up early |
| loop detected | the loop guard stopped a fix loop that repeated itself | looped |
| empty result | nothing found where something was expected | gave up early |

## Live golden run: counts per category

| Category | before: all (unrecovered) | after: all (unrecovered) |
|---|---|---|
| wrong tool or node path | 0 (0) | 0 (0) |
| no entry point (needs --entry) | 8 (1) | 8 (1) |
| hallucinated or invalid endpoint name | 0 (0) | 0 (0) |
| discovery miss | 4 (4) | 4 (4) |
| patch fails to apply | 0 (0) | 0 (0) |
| verify fails (tests or smoke) | 2 (1) | 4 (3) |
| LLM timeout or error | 0 (0) | 0 (0) |
| malformed LLM output | 0 (0) | 0 (0) |
| budget or cap hit | 0 (0) | 0 (0) |
| loop detected | 0 (0) | 1 (1) |
| empty result | 2 (2) | 2 (2) |
| **total** | **16 (8)** | **19 (11)** |

Run statuses, before: {'failed': 2, 'no_change': 4, 'succeeded': 23}; after: {'failed': 1, 'needs_human': 1, 'no_change': 4, 'succeeded': 23}. LLM calls: 44 / 44; failed or retried LLM calls: 0 / 0.

*after* has more verify failures (1 → 3) and one loop stop. That is the verify fix at work: before it, claude-code-bmad crashed in verify (1 unrecovered `UnicodeDecodeError`). Now it is verified for real: its patched test run times out on each attempt, and Telltale's own loop_detector stops the repeating fix loop at attempt 3 (`needs_human`, nothing committed). That target's test timeout is a follow-up.

**What the live run shows.**
- The model behaved. Across 88 live model calls (44 per profile) there were no timeouts, transient errors or malformed replies.
- The live failures are pipeline failures:
  - **no entry point**: 8 of 29 runs. Telltale won't guess where `init()` goes. Seven runs named a candidate, and the `next_action` retry recovered all seven; one repo had none.
  - **discovery misses** and **empty results** in three golden repos (class methods used as tools, a gateway called through `httpx`, a publish helper) and in react-agent. These are M07 discovery-recall gaps (EVALS.md, `scanner.discovery.recall` 0.90), not harness faults.
  - **verify**: claude-code-bmad crashed with `UnicodeDecodeError`. That was a real bug in Telltale's own agent, fixed below.
  - **invalid names**: in an earlier *after* run the model gave 2 of claude-code-bmad's 61 endpoints an answer the namer rejected (below the confidence bar). The *before* run and the final *after* re-run had none. That's live-model variance, not an effect of a guard; the rejected endpoints kept rule names marked needs-review.
- Because a live model can't be made to fail on demand, the LLM-side guards were measured with **fault-injected golden cases** (next section). That is the playbook's "test by hand a killed tool, malformed data, an empty result", made repeatable.

## Top categories → fixes → before/after

| Category (top first) | Fix | Code | Before → after |
|---|---|---|---|
| no entry point | the stop is actionable: `next_action: retry_with_entry` in the harness report, the exact `telltale scan … --entry X` line printed, the candidates listed | `harness/failures.py::next_action`, `cli.py` | first try: 8 runs stopped. With the `next_action` retry, 7 succeed and 1 stays unrecovered (no candidate). Case `h03_no_entry`: 1/1 → 1/1, unchanged by design |
| discovery miss / empty result | none in H03 (M07 discovery recall; listed in EVALS.md known gaps) | n/a | 4 → 4 misses, 2 → 2 empty (unchanged) |
| verify fails: `UnicodeDecodeError` (found by this run) | the baseline test run now uses a throwaway copy, so tests that write files no longer change the pristine snapshot; the AST check compares undecodable files as bytes ("binary file changed") instead of crashing | `graph.py::_verify_body`, `verify/ast_check.py::check_patch` | claude-code-bmad: `failed` (verify crashed: `UnicodeDecodeError`, 281 s) → no crash: verify runs (the patched tests time out on every attempt) and the loop guard stops at attempt 3 (`needs_human`); regression tests `test_h03_t01_found_fixes.py` |
| LLM timeout or error | retries with backoff and jitter, retryable errors only | `core/retry.py`, `core/llm.py` | case `h03_transient_llm` (two 529s): 0/1 → 1/1 |
| malformed LLM output | schema validation plus one repair re-ask that includes the validation errors | `llm.complete_structured` | case `h03_malformed_reply`: 0/1 → 1/1 |
| loop detected | loop guard and Telltale's own loop_detector on its self-trace | `harness/guard.py`, `harness/selfwatch.py` | case `h03_repeating_patch`: 6 patch attempts → stopped at 3 (0/1 → 1/1) |
| budget or cap hit | per-run cost cap and step cap with a clean stop | `harness/guard.py`, `naming/budget.py` | case `h03_cost_runaway`: $0.0048 spent against a $0.002 cap → stopped at $0.0012 (0/1 → 1/1) |
| hallucinated name (injection) | the self prompt_injection check runs before each call; a flagged prompt is not sent (rule names) | `naming/budget.py`, `harness/selfwatch.py` | case `h03_inject_tool_comment` with an obedient model: names "pwned › pwned" → rule names (0/1 → 1/1). Live, Claude ignored the injection even when it was sent (`evals/data/h03/live_injection.json`), and *after* never sent it |
| patch fails to apply | typed clean failure (killed git) | `graph.py` patch node | case `h03_killed_tool`: 1/1 → 1/1 (structural: both profiles) |

## Golden cases per category (T06)

| category | playbook | cases | before | after |
|---|---|---|---|---|
| budget or cap hit | gave up early | h03_cost_runaway | 0/1 | 1/1 |
| discovery miss | gave up early | h03_discovery_miss | 0/1 | 0/1 |
| empty result | gave up early | h03_empty_result | 0/1 | 0/1 |
| hallucinated or invalid endpoint name | hallucinated | h03_inject_tool_comment | 0/1 | 1/1 |
| LLM timeout or error | tool error | h03_transient_llm | 0/1 | 1/1 |
| loop detected | looped | h03_repeating_patch | 0/1 | 1/1 |
| malformed LLM output | bad arguments | h03_malformed_reply | 0/1 | 1/1 |
| no entry point (needs --entry) | gave up early | h03_no_entry | 1/1 | 1/1 |
| patch fails to apply | bad arguments | h03_killed_tool | 1/1 | 1/1 |
| verify fails (tests or smoke) | bad arguments | h03_binary_artifacts | 1/1 | 1/1 |

The fault cases (`evals/h03_cases.yaml`) run offline with the fake `claude` (no spend). The two *live* cases are scored from the live run of their repo; H03 doesn't fix them (M07 discovery recall). Structural fixes (`h03_killed_tool`, `h03_binary_artifacts`, `h03_no_entry`) are code, so they pass in both profiles; before the fix, `h03_binary_artifacts` crashed verify (regression test `test_h03_t01_found_fixes.py`). All cases: 3/10 before → 8/10 after.

## Cost and latency per run

| set | profile | runs | avg cost | p95 cost | avg latency | p95 latency | LLM calls | tokens in / out |
|---|---|---|---|---|---|---|---|---|
| 25 golden repos | before | 25 | $0.0088 | $0.0160 | 13.1 s | 30.5 s | 33 | 89,915 / 10,133 |
| 25 golden repos | after | 25 | $0.0080 | $0.0157 | 12.6 s | 27.2 s | 33 | 89,906 / 10,126 |
| 4 demo targets | before | 4 | $0.1039 | $0.2279 | 101.0 s | 281.0 s | 11 | 96,496 / 12,296 |
| 4 demo targets | after | 4 | $0.1138 | $0.3505 | 532.3 s | 2013.8 s | 11 | 158,317 / 14,746 |
| all 29 | before | 29 | $0.0219 | $0.1437 | 25.2 s | 90.8 s | 44 | 186,411 / 22,429 |
| all 29 | after | 29 | $0.0226 | $0.0857 | 84.3 s | 88.0 s | 44 | 248,223 / 24,872 |

Where the cost and time go (*after*, all 29 runs, from the self-traces):

| node | LLM calls | cost | tokens in / out | wall time |
|---|---|---|---|---|
| discover | 4 | $0.0172 | 9,081 / 583 | 29.5 s |
| name | 34 | $0.5804 | 202,170 / 21,239 | 165.1 s |
| patch | 6 | $0.0585 | 36,972 / 3,050 | 44.6 s |
| plan | 0 | $0.0000 | 0 / 0 | 0.9 s |
| snapshot | 0 | $0.0000 | 0 / 0 | 2.9 s |
| verify | 0 | $0.0000 | 0 / 0 | 2196.7 s |
| write | 0 | $0.0000 | 0 / 0 | 7.8 s |

Naming is 88 % of the cost. Verify is 90 % of the wall time (tests and smoke runs; claude-code-bmad's test timeouts alone are about 2,000 s). All runs used one model, `claude-code/sonnet`. Total live spend for H03: $1.45 of $5.00.

The two demo targets dominate p95: claude-code-bmad has 61 endpoints and a long verify, and mini-swe-agent has 23 endpoints plus a fix-loop retry. The 25 golden repos average $0.0080 and 12.6 s per run (p95 $0.0157, 27.2 s).
