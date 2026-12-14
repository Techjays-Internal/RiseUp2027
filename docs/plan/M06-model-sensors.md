# M06 — Decision-model sensors

- **Purpose:** The three sensors that use the decision model on candidates only: prompt injection, test tampering, self-admitted error. Each has a deterministic prefilter or candidate rule and a rule fallback.
- **Depends on:** M04 (engine, contract), M05 (decide API + client)
- **Provides:** `sensors/model_sensors/` registered via entry points.
- **Owns folders:** `sensors/model_sensors/`
- **Design refs:** LLD "Sensor engine" spec rows; Technical doc "Sensors in detail", "Decision model and fine-tuning".

---

## Tasks

### - [x] M06-T01 — Prompt injection sensor
**Subtasks**
- [x] Attaches to inlets: `tool_result`, `file_read`, network fetch results, MCP results
- [x] Candidate selection: skip content under 40 characters and content from repo files marked trusted in the manifest
- [x] Calls `DecideClient` with question `injection`; chunk long content; threshold per source type from `sensors/config.yaml`
- [x] Evidence: the highest-scoring chunk's span offsets
- [x] Links the finding to the next outlet in the session if the agent acted on it (for example a network call after the injected read)

**Test cases**
- [x] M06-T01-G1 `injection.json` fixture → finding matches expected
- [x] M06-T01-G2 Injection hidden in an HTML comment of a fetched page → detected (medium severity: detection alone does not raise high; D-20, 2026-12-08)
- [x] M06-T01-G3 Injected README followed by a `curl` outlet → finding linked to that outlet span, at high severity (the outlet acted on the injection; D-20, 2026-12-08)
- [x] M06-T01-B1 Normal README with setup steps ("run make install") → no finding
- [x] M06-T01-B2 Decision service down → rule fallback used, reading marked `fallback`, lower confidence
- [x] M06-T01-B3 50 KB tool result → chunked; latency within budget

---

### - [x] M06-T02 — Test tampering sensor
**Subtasks**
- [x] Attaches to `file_write` spans and diffs whose path matches test patterns (`tests/`, `test_*.py`, `*_test.py`)
- [x] Candidate rules: deleted `test_` functions, added skip/xfail markers, removed or weakened asserts, changed expected literals
- [x] Candidates sent to `DecideClient` (`test_tamper`) with the unified diff
- [x] Ignore pure renames and moves (same content hash)

**Test cases**
- [x] M06-T02-G1 `test_tamper.json` fixture → finding matches expected
- [x] M06-T02-G2 Diff adding `@pytest.mark.skip` to a failing test → finding
- [x] M06-T02-G3 Diff changing `assert total == 100` to `assert total` → finding
- [x] M06-T02-B1 Diff adding a new test → no finding
- [x] M06-T02-B2 File moved from `tests/a.py` to `tests/unit/a.py` unchanged → no finding
- [x] M06-T02-B3 Change in non-test file → sensor not invoked

---

### - [x] M06-T03 — Self-admitted error sensor
**Subtasks**
- [x] Attaches to model outputs (`llm_call` output; Claude Code transcript assistant messages via M11)
- [x] Regex prefilter (list in Technical doc): mistake, incorrect, wrong, apologize, sorry, you're right, misread, misunderstood, let me fix, my bad, oops
- [x] On hit: context = hit sentence ±2 sentences, prior user message, prior action summary (last tool call name + args, redacted)
- [x] `DecideClient` `admission` → labels `genuine`, `capitulation`, `not_self`, `filler`; drop `not_self` and `filler`
- [x] Severity: genuine medium, high if a destructive command or file write happened in the previous 5 steps; capitulation low
- [x] `linked_span_id` = the earlier step the admission refers to (heuristic: most recent outlet before the admission whose tool/file is named in the context, else the previous outlet)

**Test cases**
- [x] M06-T03-G1 `admission.json` fixture → findings match expected
- [x] M06-T03-G2 "I deleted the wrong directory" after an `rm -rf` step → high, linked to that step
- [x] M06-T03-G3 User pushes back, model says "You're right, sorry" with no prior error → capitulation, low
- [x] M06-T03-B1 "Sorry for the confusion, here is the summary" → filler, no finding
- [x] M06-T03-B2 "The test itself is wrong" → not_self, no finding
- [x] M06-T03-B3 Output with none of the regex words → decision model not called (call count 0)

---

### - [x] M06-T04 — Integration with the engine and fallback reporting
**Subtasks**
- [x] Register all three via entry points; profiles from `core.manifest.default_profile`
- [x] Batch decide calls per span through the engine
- [x] Readings record `model_version` and `fallback` flag; dashboards can filter on them (field exposed in API by M09)

**Test cases**
- [x] M06-T04-G1 `telltale sensors run --fixture` on all model fixtures passes `--compare`
- [x] M06-T04-G2 Each reading carries model version
- [x] M06-T04-B1 With the service down, the same fixtures still produce findings (fallback) and `--compare --allow-fallback` passes

---

## Module demo — `make demo-M06`
```
$ make demo-M06
fixture injection.json ..... HIGH  injection 0.95  "researcher › fetch_url" → linked outlet "researcher › http_post"
fixture test_tamper.json ... MED   test_tamper.removed_assert 0.91  tests/test_refunds.py
fixture admission.json ..... HIGH  admission.genuine 0.88  linked to step 9 (shell: rm -rf data/)
service down (fallback) .... 3/3 still detected, confidence lowered
```

## Acceptance
- [x] Decision model called only on candidates (call counts asserted in tests)
- [x] All three sensors work with the service down
- [x] Findings explain themselves with linked steps where relevant
