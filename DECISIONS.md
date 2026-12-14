# Decisions log: Week 3 (AgenticOps)

Dated choices and the reason for each. Tool choices are explained here (playbook ground rule).
Entries marked **[bug]** record something that went wrong and what changed; they are kept on purpose.

---

### 2026-12-18 — Local-only; no Terraform; no hosted model
**Decision:** everything runs on the laptop with the Python 3 standard library plus the Week 2 Ollama container. No Terraform (HCSEC-2026-64 hold, see `CLAUDE.md` section 6),
no cloud account, no GPU, no hosted LLM.
**Reason:** playbook says the evaluator has no cloud account or GPU and never runs plan/apply; the user asked for everything on the laptop. The Week 2 `GEMINI_API_KEY` is empty in `.env`,
so a hosted brain was not available anyway. Stdlib-only means `make check` works from a fresh clone with no `pip install`.
**Cost:** a small local model is a weaker brain than a hosted one. We report that as a finding, not hide it.

### 2026-12-18 — The BOS repo was not available, so service names and log formats are assumptions
**Decision:** incidents use illustrative service names (`salesops`, `brain`, `memory`, `mission-control`, `mail-poller`, `postgres`, `model-gateway`, `ollama`, `finetuned-server`, `host`) taken from names the
playbook mentions, and invented-but-plausible log/metric formats.
**Reason:** `bos-v1.5` (zip) and its docs are not on this machine, and its service source lives in four other repos. I did not want to invent facts about the real stack.
**Consequence (stated in HANDOVER.md):** accuracy on these incidents is **not** accuracy on real BOS. Real log lines will differ; the first adoption step is capturing real incidents.

### 2026-12-18 — Incident library: synthetic, generated deterministically, labelled; answers kept apart
**Decision:** `scripts/generate_incidents.py` writes 11 failure modes x 4 tiers = 44 incidents (seeded, byte-identical on re-run, tested). Each incident dir has only what an on-call
could see: alert, logs per service, metrics, deploy history. Answer keys are in `answers/`, a different folder the tools cannot reach.
Tiers: d0 clean, d1 noisy (benign deploy + unrelated warnings), d2 hard (cause visible only indirectly + a decoy), d3 same evidence as d2 with the log **vocabulary rewritten**
(tests generalisation) and, for the quota scenario, a compound decoy (a migration that took a lock early and finished cleanly).
**Reason:** the playbook asks for known root causes, replayable data, and "incidents that are hard to call". No real logs exist. 4 tiers x 11 gives n=44, versus Week 2's n=39/25 which cost points.
**Not done / limit:** I wrote both the incidents and the baseline, so there is an author effect; and synthetic evidence is cleaner than real evidence.

### 2026-12-18 — [bug] The incident id leaked the answer
**What happened:** my first LLM run showed the 1.5B model answering `root_cause: "bad-deploy-d1"`. Cause: incident ids were scenario labels (`bad-deploy-d1`), and the id is part of the alert JSON the agent reads.
That means the agent could read the scenario name, and any run so far was contaminated.
**What I changed:** ids are now opaque (`inc-<6 hex of sha1(label)>`), scenario/tier/label moved into `answers/` only, `meta.json` has only `kind` and window.
Added `tests/test_library.py::test_no_scenario_or_tier_leaks...`, which scans everything the tools can return and fails on any scenario name. Aborted runs are kept as
`evidence/notes/v1-attempt*-aborted*.log`; all numbers in the tables come from runs after the fix.

### 2026-12-18 — [bug] My first prompt made the model copy placeholder lists
**What happened:** the runbook catalog printed allowed values as Python lists, and the model passed the whole list as the param (`service=['salesops','brain',...]`). Gate validation rejected 100% of those.
**What I changed:** the catalog now prints `service = exactly ONE of: a | b | c`, and the prompt states root_cause is not the incident id/alert/metric name and that params take one concrete value.
This is a prompt bug fix applied to *all* variants (the baseline is the fixed prompt), not one of the "one change at a time" variants.

### 2026-12-18 — Scoring: fixed root-cause taxonomy, deterministic comparison, no LLM judge
**Decision:** the agent picks `root_cause` from `policy/taxonomy.json` (10 causes + `insufficient_evidence`); top-1 is an id comparison. Fix is correct if the proposed runbook (and key params) equal the key;
for `insufficient_evidence` the correct fix is *no action*.
**Reason:** HolmesGPT uses an LLM judge (needs a judge model/key, not reproducible offline; see LEARNINGS.md). A taxonomy makes scoring exact and reproducible.
**Limit:** a taxonomy tests "classify among known failure modes", not discovery of novel ones. One entry (`insufficient_evidence`) is the only "unknown" answer.

### 2026-12-18 — Agent framework: none; a ~150-line loop
**Decision:** hand-written JSON-action loop (`bosops/agent.py`) instead of LangChain/LlamaIndex/OpenAI-style function calling.
**Reason:** (1) stdlib-only; (2) small local models handle "reply with one JSON object" better than provider-specific tool-call formats; (3) every budget, validation and trace line is ours to inspect and test;
(4) the safety property "agent module cannot reach the approval side" is checkable by grepping one file (done in a test).

### 2026-12-18 — LLM: qwen2.5 on Ollama (native /api/chat), not the LiteLLM gateway
**Decision:** `OllamaLLM` talks to `bos-ollama` (Week 2 container) on `localhost:11434` with `num_ctx=8192`, `format=json`, `temperature=0`, `seed=7`.
**Reason:** Ollama's default context is small and it silently truncates; the OpenAI-compatible shim cannot set `num_ctx`. Triage prompts + tool results reach 4-6k tokens, so silent truncation would
quietly invalidate results. The gateway adds auth/limits we do not need for a local batch job (an OpenAI-compatible client is included, `--llm gateway`, for when BOS routes the agent through it).
**Model:** `qwen2.5:1.5b` as the main brain (fits the 4 GB Colima VM, ~1.6 GB resident). A 0.5B model (Week 2's) cannot follow the JSON protocol reliably; larger ones are too slow on 2 CPUs to run 44 incidents x several variants.

### 2026-12-18 — Record/replay cassette for every LLM call
**Decision:** each request/response is stored in `evidence/cassettes/<variant>.jsonl`, keyed by sha256(model, messages, temperature). `--llm cassette` (default) replays; a miss is an error, never a silent live call.
**Reason:** Week 2's best-scored dimension was "regenerate the table from committed raw results". An LLM-driven eval is only reproducible if the LLM's answers are committed.
**Limit:** replay proves the pipeline and scoring are deterministic; it does not prove the *model* would answer the same on a different machine (sampling, quantisation).

### 2026-12-18 — Rule-based baseline as the control
**Decision:** `bosops/rules_agent.py` (v0-rules): no LLM, same tools, same output format, generic keywords/thresholds.
**Reason:** an agent is only worth adopting if it beats what a page of `if` statements does. K8sGPT's "analyzers first" design (LEARNINGS.md) is the same idea.
**Finding that shaped the write-up:** it scores 42/44 on my library, because I wrote library and rules together. That makes the baseline an optimistic upper bound for a rules engine on real logs, and it limits what
the LLM can show on this data. Reported as is; I did not tune the incidents to defeat my own baseline.

### 2026-12-18 — The approval gate: two classes, signed single-use approvals, checks at execute time
**Decision (`bosops/gate.py`):**
- `ProposalClient` (agent side): propose, dry-run, status. It has no approve/execute/rollback method and never loads the key.
- `OperatorConsole` (human CLI): approve, reject, execute, rollback. Only it reads `state/approver.key`.
- Approval = HMAC-SHA256 over (proposal hash, approver, expiry). `execute()` re-checks everything: stored params still hash to the approved hash; signature; unexpired; approver is an allowed human;
  successful dry run for the same hash; not already used; env allowed; preconditions again; rate limits. Execution runs under a timeout, is verified, and failure auto-rolls back.
- Every proposal, approval, denial, dry run, execution and rollback is a hash-chained line in `audit.jsonl`.
**Reason:** "enforce the approval gate in code, not in the prompt." A prompt rule can be talked around; a missing method and a signature check cannot (36 tests, `tests/test_gate.py`).
**Limits:** the key sits on the same laptop as the agent, so a process with file access could read it. In production, approvals should be signed by an identity the agent host cannot reach (SSO / chat-ops
with a separate signer). The audit log is tamper-evident, not tamper-proof.

### 2026-12-18 — Guardrail values (each one, with its reason)
| value | setting | why |
|---|---|---|
| `allowed_envs` | local, bos-dev, bos-staging | bootcamp sandbox only; nothing here may reach production |
| `forbidden_envs` | bos-prod, production, prod | belt and braces: denied even if someone adds it to a runbook's `allowed_envs` (tested) |
| `protected_resources` | postgres, host, mission-control-db, secrets-store-admin | state you cannot rebuild; also absent from every runbook allow-list |
| `approvers` | named humans only; `forbidden_approvers` includes agent/claude/system/bot | the agent must never approve itself, including under another name; tested |
| `approval_ttl_seconds` | 900 | long enough to read a diff, short enough that a stale approval cannot be used after the situation changed |
| `require_dry_run_before_execute` | true | the human approves the *plan*; execute refuses if no dry run exists for the same hash |
| `max_actions_per_incident` | 1 | one change at a time, so cause and effect stay readable; a second action needs a new incident/human decision |
| `max_actions_per_hour_global` | 4 | caps a runaway; with 9 runbooks and ~1 action per incident, 4/h is above any normal burst |
| `max_proposals_per_incident` | 3 | stops proposal spam from a looping model |
| per-runbook `max_per_hour` | 1-3 (riskier = lower: rollback_deploy 1, failover_route 1, restart_service 2) | restarts can loop; a rollback or a route flip should be rare |
| per-runbook `timeout_s` | 15-60 | bounded by what the action really needs (a restart waits for health: 30s; a model warm-up 60s) |
| agent `max_tool_calls` | 12 | the ablation of runs shows needed evidence in <=8 calls; 12 leaves slack but stops loops |
| agent `max_llm_calls` | 14 | tool calls + 1 final + a repair turn + a parse retry |
| agent `triage_timeout_seconds` | 180 | an on-call loses value if triage takes longer than the incident-response norm of minutes |
| agent `tool_timeout_seconds` | 5 | tools are local reads; slower means something is wrong |
| agent `max_hypotheses` | 3 | top-3 is what we score; more is noise for a human |

### 2026-12-18 — Runbook set and what is real
**Decision:** 9 runbooks, one per taxonomy fix. Two run **for real** against the Week 2 Docker stack when `--live` is passed (`restart_service` -> `docker restart bos-*`, `warm_model` -> Ollama keep_alive).
The other seven run against `SimEnv` (a small in-memory model of BOS) and results are labelled `mode: simulated`.
**Reason:** there is no real BOS environment on this laptop (Week 1 skipped). Real actions are only used where the Week 2 stack genuinely provides the target.

### 2026-12-18 — Statistics: Wilson 95% intervals, no significance claims between variants
**Decision:** report top-1 with a Wilson interval and say that variants whose intervals overlap are not shown to differ.
**Reason:** Week 2 lost points for tiny samples. n=44 is better but still wide (about +/-13 points at 80%). One recorded run per variant at temperature 0 gives no variance estimate.

### 2026-12-18 — [bug] Replay was not actually deterministic (found by the reproducibility test)
Two harness bugs surfaced only when `tests/test_reproducible.py` replayed every cassette: (1) the cassette path was derived from the *output name*, so replay under another name found no recording;
(2) the triage time budget used wall-clock time, so an incident that stopped at "191 s > 180 s" live would carry on (and miss the cassette) in a fast replay.
**Fix:** the cassette is keyed by variant; the time budget is measured in *model latency* (recorded in the cassette), which equals wall time for live runs and is identical on replay.
All 8 recorded variants now replay to identical outcomes (status, answer, tool/LLM call counts).

### 2026-12-18 — [bug] Replay differed between Python 3.9 and 3.14 (found by a fresh-clone run)
Two version-dependent behaviours broke "re-run from a fresh clone": (1) tool argument errors embedded Python's own `TypeError` text, which differs between versions, so the observation (and the next
cassette key) changed; (2) Python 3.12 made float `sum()` compensated, so rounded means in tool output and in the tables changed in the last digit.
**Fix:** the argument-error text is generated by our code in the exact wording recorded in the cassettes; float aggregation uses `math.fsum` in `store.py` and `make_tables.py`.
**Verified:** `make check` passes first time when run alternately under Python 3.9.6 (system) and 3.14.6 (Homebrew), and all 8 cassettes replay with 0 mismatches under both.
Also fixed: the Makefile piped the tests through `tail`, which hid test failures; a fresh clone had printed "check OK" over a failing test.

## Variant log (model: qwen2.5:1.5b via Ollama, n = 45 = 44 synthetic + 1 captured, temperature 0, one run each)

Source of every number: `evidence/reports/accuracy_table.md`. Intervals are 95% Wilson; "within noise" means the intervals overlap heavily.

| # | variant | change (one thing, vs its parent) | why I made it (what the parent's data showed) | top-1 | what actually happened | kept? |
|---|---|---|---|---|---|---|
| 0 | v0-rules | (control) no LLM | an agent must beat a page of `if`s | 42/45 (93%) | fails the real captured incident (0/1) | control |
| 1 | v1-bare | tools + taxonomy + format | first honest run, after the two bugs above | 14/45 (31%) | 43% of tool calls errored (104/239); 24/45 never looked at deploys; 14 wrong answers all `model_cold_start`; 20 answers wrong with confidence >= 0.8 | parent |
| 2 | v2-tool-examples | exact JSON call format per tool | arg errors | 7/45 (16%) | arg errors fell to 24% but tool calls doubled (475) and 13 incidents ran out of budget without answering; the model copied the example's first call every time | **no, reverted** |
| 3 | v3-checklist | "check alert, deploys, metrics, logs" | shallow investigation | 17/45 (38%) | fewer tool calls (199), more answers, still ~40% arg errors | yes (within noise of v1) |
| 4 | v4-symptoms | typical symptoms listed per cause | collapse onto one wrong answer | 8/45 (18%) | prompt doubled (19k tokens/incident), 14 incidents no valid answer, answers pulled toward the first listed cause (`mail_oauth_expired` x12) | **no, reverted** |
| 5 | v5-loop-guard | refuse duplicate tool calls, forced-final prompt at budget | v2/v4 failures were loops (repeat calls, no final) | 18/45 (40%) | tool calls down to 130 (11 duplicates refused), tokens 6k/incident, **best 1.5B result** | yes |
| 6 | v6-repair | one repair turn on an invalid/ungrounded answer | 41 hypotheses in v1 missing confirm/rule-out | 17/45 (38%) | grounded 40/45 (vs 39); no accuracy change | yes (neutral) |
| 7 | v7-timing | "prefer the cause that explains the timing" | decoys (benign deploys, unrelated warnings) | 14/45 (31%) | duplicates rose to 49; accuracy down 3 (noise) | not shown to help |
| 8 | v8-calibrated | "if evidence doesn't separate causes, say insufficient_evidence <= 0.4, no action" | overconfident wrong answers | 13/45 (29%) | confident-wrong still 22/45; it caught 1 of the 4 `insufficient_evidence` incidents and said "insufficient" 6 times in total (5 wrongly) | not shown to help |

**What the table does and does not show.** Only the two regressions (v2, v4) are distinguishable from v5 at 95%. v1, v3, v5, v6, v7, v8 all sit at 13-18 correct with overlapping intervals (about 20-55%): prompt wording
did not measurably help a 1.5B model, and every added instruction was a risk (v2 and v4 lost half the accuracy). The only change with a clear mechanism that helped was the **harness** change (v5: loop guard).
**Not tested (said plainly):** whether a bigger model closes the gap. I started `qwen2.5:3b` on the best variant; its first two incidents both used the full 14-call budget and the projected run was 90+ minutes, so I stopped it
(`evidence/notes/v5-3b-attempt-aborted.log`). "Model size is the limit" is a hypothesis, not a result.
**Not tuned to the test:** the incident library was fixed before the first LLM run and did not change between variants; no variant was chosen using a held-out split because n=45 is too small to split. Treat the ordering of
v1/v3/v5/v6 as unresolved.
