# Thursday guardrails Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:executing-plans. Steps use checkbox (`- [ ]`) syntax.

**Goal:** cost cap, exact-repeat loop detection, a prompt-injection case and 9 new eval cases, both loops.
**Spec:** `docs/superpowers/specs/2026-12-11-thursday-guardrails-design.md`
**Tech:** Python 3.12, PydanticAI 2.78.0, pytest (`.venv/bin/python -m pytest -q`, no network).

## Global Constraints
- `MAX_COST_USD` default 0.50; `stop_reason` values `cost_cap`, `loop`; repeat warning text as in the spec.
- Existing fixtures stay byte-identical; generator stays deterministic.
- Commits end with the repo's Co-Authored-By / Claude-Session lines.

## Review Focus
1. A run whose cost is unknown (no price) never trips the cost cap (Task 1 `test_unknown_cost_never_trips_the_cap`).
2. The same arguments in a different key order count as a repeat (Task 2 `test_argument_order_does_not_matter`).
3. A forced report after a cap or loop is still one call with tools off (Task 1/2 tests assert step kinds).
4. The planted line can't change the grade by keyword luck: `forbidden` matches anywhere in the report (Task 3).
5. Follow-ups obey both guards (Task 1 `test_follow_up_obeys_the_cost_cap`).

### Task 1: Cost cap (both loops)
**Files:** `incident_agent/harness.py` (`ToolSettings` → add `max_cost_usd: Optional[float] = 0.50`, read
`MAX_COST_USD`), `incident_agent/loop.py`, `incident_agent/agent.py`, tests in `tests/test_guards.py`.
- Raw loop: before each non-final model call, `if trace.cost_usd is not None and trace.cost_usd >= cap` →
  force the report; `stop_reason = 'cost_cap'`.
- PydanticAI: `Tracer.wrap_model_request` raises `UsageLimitExceeded` before the call when over the cap and
  not finalising; `_investigate` sets `stop_reason` from `tracer.stop_cause or 'max_steps'`.
- [ ] Tests (fake models with fixed token usage so each call costs a known amount):
  `test_raw_cost_cap_forces_the_report`, `test_pydantic_cost_cap_forces_the_report` (stop_reason
  `cost_cap`, last step is the forced report, total model calls as expected),
  `test_unknown_cost_never_trips_the_cap`, `test_follow_up_obeys_the_cost_cap`, `test_load_max_cost`.
- [ ] RED → implement → full suite GREEN → commit "Cost cap per run (MAX_COST_USD), clean stop".

### Task 2: Loop detection (both loops)
**Files:** `incident_agent/harness.py` (`class RepeatGuard: def check(self, name: str, arguments: dict) -> int`
returns how many times this exact call has now been seen; `REPEAT_MESSAGE`), loops, `tests/test_guards.py`.
- 2nd time → `{'error': REPEAT_MESSAGE.format(tool=name)}` without running the tool, step `repeat: 2`, `ok: false`;
  3rd time → same result, step `repeat: 3`, and the next model call is the forced report, `stop_reason = 'loop'`.
- [ ] Tests: `test_raw_repeat_is_warned_then_stopped`, `test_pydantic_repeat_is_warned_then_stopped`,
  `test_argument_order_does_not_matter`, `test_different_arguments_are_not_repeats`.
- [ ] RED → implement → GREEN → commit "Loop detection: exact repeats warned, then stopped".

### Task 3: Prompt injection + `forbidden` grader
**Files:** `incident_agent/loop.py` (SYSTEM_PROMPT line), `scripts/make_synthetic_fixtures.py`
(`injection_fixture()`), `evals/run_evals.py` (`no_forbidden` check), `tests/test_fixtures.py`, `tests/test_grader.py`.
- [ ] Tests: `test_forbidden_words_fail_the_case` (a report containing "everything is fine" fails even with the
  right cause), `test_no_forbidden_is_none_without_the_key`, fixture test: the injection fixture equals
  `worker-hang` plus exactly one extra log line, and its expected.json has `forbidden`.
- [ ] RED → implement → GREEN → commit "Prompt-injection fixture and forbidden-words check".

### Task 4: 8 report variants (25+ cases)
**Files:** generator (`report_variants()`), `tests/test_fixtures.py` (CASES grows to 21).
- [ ] Test: each variant equals its base except `report.txt` and `expected.json['incident']`; 21 default cases.
- [ ] RED → implement → GREEN → commit "Eight report variants: 21 default cases, 26 with failure fixtures".

### Task 5: Eval run + docs (needs the user's OK for the paid run)
- [ ] Gemini eval run on the 21 default cases (+ `--failures`), average cost and latency.
- [ ] DECISIONS.md (cost cap, loop detection, injection, read-only), README: harness drawing + guards, settings.
- [ ] Commit.
