# Decisions: Week 1

The decisions made while building Sherlog's first version, with the reason for each. Grouped by topic, not by order.

## 1. Setup and scope

- **Python 3.12.** The system default is 3.14, where framework and eval-tool support was uncertain. 3.12 satisfies `>=3.11` in `pyproject.toml`.
- **Full Week 1 scope kept.** The raw loop and the framework spike were collapsed into one framework-agnostic tool layer plus loop, followed by a time-boxed framework comparison (section 5).
- **The `bootcamp-submit` step is deferred** by the owner and is not part of this build.

## 2. Data: SR-BH 2020

- **Source:** Harvard Dataverse, doi:10.7910/DVN/OGOIXX, a single CSV, CC0. Public data only; no company logs.
- **Download:** needs a browser-like User-Agent (the default Python one gets a 403) and resumes with HTTP ranges.
- **Cleaning:** 2 all-null rows dropped, leaving 907,813 requests (525,193 normal, 382,620 attack). The published counts differ by a couple of rows. No row is both normal and attack, and none is unlabelled.
- **Source IPs are synthetic.** Every real `src_ip` is the router (`172.26.0.1`), so the case builder assigns seeded synthetic IPs and timestamps. Campaigns therefore exist by construction.
- **July only.** Collection spans 2020-07-17 to 07-30, plus about 4.7K rows from 2020-11-01/02 that look like a later restart. Golden windows are cut from July only. Traffic is very uneven (477K rows on Jul 18, 279K on Jul 29).
- **No label leakage.** The `requests` table has no labels, no cookie column and no `response_http_status_message` (almost always "Not Found" for attacks, which would give the answer away). Labels live only in a separate `answers` table.
- **Class mix is skewed:** SQL injection (CAPEC-66) about 250K rows, path traversal about 21K, code injection about 16K, command injection about 7.5K, scanning (CAPEC-310) only about 2.7K. Scanner and XSS cases needed care to find enough clean rows.

## 3. Golden set (13 cases)

- **Labels are noisy, so cases are filtered.** About 3.6K rows labelled normal carry real SQL-injection payloads, and many rows labelled SQLi have harmless paths. Benign rows are accepted only if a payload filter finds nothing suspicious, and attack rows only if they carry the label **and** a recognisable payload. The cases test "finds real, recognisable attacks", not "agrees with the dataset's labels".
- **The benign filter also rejects scanner fingerprints** that the dataset labels "Normal": OWASP ZAP tokens and `*.owasp.org` canary domains, `${...}` and `chr(...)` template-injection strings, `=https?:` URL values, and random-string user agents. The first real-model run showed the agent correctly flagging these, so the filter was widened instead of teaching the model to ignore real probes.
- **Fixed window:** 2020-07-18 10:00 to 11:00 UTC for every case.
- **Synthesised rows are flagged by request-ID prefix:** `d*` double-encoded traversal (real payloads wrapped in two encoding layers), `s*` benign-but-scary blog searches, `m*` malformed rows.
- **Known gap:** the benign background is mostly homepage hits, because the clean filter is strict, so false-alarm cases are easier than real traffic.
- **Known gap:** the attack payloads are exactly what the rules in `agent/signatures.py` recognise, so a scripted policy over those rules scores 13/13. That proves the machinery, not the agent's quality.
- **Dev set only.** The set has been changed after seeing real-model failures (benign filter, prompt rule), so its scores are not held-out scores. A held-out split is still to be built.
- **Graders are code, not a model.** A case passes only if every check passes: verdict, attack type, attacker-IP recall, campaigns kept separate, no false campaigns, no blocks on benign traffic, evidence IDs exist, clean "no data" handling. The answer key is never visible to the agent.

## 4. Agent and tool design

- **Typed final report through a terminal tool**, not "parse JSON from text". The tool's schema is `ReportBody`; the engine adds `period` and `incomplete`. Invalid reports go back to the model as tool errors.
- **Evidence must exist.** Every cited request ID is checked against the window. Invented IDs are rejected up to twice, and after that the report is accepted so the grader can fail the case.
- **Tools never raise.** They return `{"error", "hint"}`, validate arguments first, take structured filters only (no free SQL), escape LIKE wildcards, cap `query_logs` at 50 rows and truncate long values.
- **`match_signatures` sweeps the whole window** (15 rules, payloads decoded up to 3 layers), so low-and-slow attacks do not depend on the model looking at the right IP. A hit is a lead, not proof; the prompt tells the model to check context (a blog search for "union select" is not an attack).
- **A campaign needs attack evidence.** The system prompt says high volume alone, rotating user agents, a few login-form POSTs and crawler-like browsing are not evidence; if the model is only suspicious it says so in the summary and leaves campaigns and actions empty. This was added after one run listed a busy but harmless IP as a "suspected" scanner. The risk is the opposite error; the low-and-slow case (10 payload requests in 2,000) still passes.
- **Bounded runs.** Step cap of 20; at the cap, one tool-less call asks for a partial report, marked `incomplete`. A provider error yields an `unclear` incomplete report, never a crash. A connection error or timeout retries the whole run once, which is safe because runs are read-only.
- **Tools must be thread-safe.** Pydantic AI runs a step's tool calls concurrently, and a shared DuckDB connection failed with `ResourceInUseException`. Every query in `LogStore` now holds a lock, with a 16-thread regression test.
- **Proposals, not actions.** Recommended actions are only written into the report. Blocking an IP needs confidence of at least 0.8 and a TTL of 1 to 24 hours.
- **Temperature is opt-in** (`SHERLOG_TEMPERATURE`), because `claude-haiku-5-5` rejects `temperature=0`. LiteLLM runs with `drop_params=True`, and `tenacity` is a declared dependency because LiteLLM's retries import it.
- **Offline test model.** `--model fake` runs a scripted policy through loop, tools, graders and runner without a key. It is a test double, not a baseline.
- **Prompt text names the tool each engine actually has** (`final_result` under Pydantic AI, `submit_report` in the raw loop), after a report claimed "no submit_report tool was available".

## 5. Framework comparison and outcome

### Candidates and method

Pydantic AI 2.78, LangGraph 1.2 and Google ADK 2.15, compared against the hand-written loop. The goal was a framework we would not be forced to leave in Weeks 2 and 3 or after. Everything was exercised offline with scripted models, in `spikes/`, and then checked against a real model (see "Outcome with a real model").

### Comparison 1: building Week 1's agent

| | Hand-written loop | Pydantic AI | LangGraph |
|---|---|---|---|
| Code for the same behaviour | `loop.py`, 169 lines | spike 114 lines (25 are tracing) | spike 195 lines |
| Our argument models as tool schemas | native | identical JSON schemas via `Tool.from_schema` | identical via `args_schema` |
| Typed output with retry on invalid | hand-written | built in (`output_type`, retries) | hand-written, about 15 lines |
| Reject invented request IDs | hand-written | `output_validator` + `ModelRetry` | hand-written |
| Step cap | counter | `UsageLimits(request_limit)`, raises | `recursion_limit` counts supersteps, not calls; raises with no partial report |
| Partial report at the cap | yes | no, had to add | no, had to add |
| Trace in our JSONL format | native | about 25 lines (hooks) | about 35 lines (callback) plus hand-logged validation failures |
| Cost cap | not yet | `UsageLimits(cost_limit)`, needs price data | raise from a handler works |
| Offline test model | our fake | `FunctionModel` / `TestModel` | fake `BaseChatModel` |
| Install size | tiny | slim, plus anthropic and openai extras | 574 MB venv |

ADK was not part of this build spike; it was assessed through Comparison 2.

### Comparison 2: ten future requirements (all three frameworks)

| Requirement | Pydantic AI | LangGraph | ADK |
|---|---|---|---|
| F1 pause for human approval, resume in a new process | native | native | native (about 30 lines) |
| F2 campaign memory across windows | our code (about 25 lines) | our code (about 25) | our code (about 25) |
| F3 crash-safe / scheduled runs | native via DBOS integration; plain tools are not checkpointed | native checkpointer; the default async durability silently lost a crashed run | native resumability |
| F4 context trimming at about 60% | native | glue; a documented option failed | native (absolute-token threshold) |
| F5 cost and step caps, loop detection, untrusted tags, action policy | cost and step native; the rest about 40 lines | about 35 lines; `recursion_limit` is the wrong unit | about 45 lines; step cap raises |
| F6 OpenTelemetry and trajectory graders | native | glue; `langsmith` is a hard dependency | native OTel; our graders hosted as a custom metric |
| F7 frontier, small and open-weight models by config | native: anthropic, openai, groq, together, mistral, ollama, vllm | via `langchain-litellm` (0.x) | via LiteLlm |
| F8 concurrency, streaming | native | native | native |
| F9 sub-agents with shared caps | native, usage rolls up | native; the cap is our code | glue; caps not shared |
| F10 maturity | 193 releases in 12 months; breaking 2.0 in June 2026 | 53 releases; storage major bumps; open checkpoint-integrity issues | 66 releases; breaking 2.0 in May 2026; mandatory `google-genai` types |
| Framework-touching code to switch away | about 160 lines | about 175 | about 190 |

Probes are in `spikes/*/future/`. Each claim was run, not read from docs.

### Outcome per framework

| Framework | Outcome | Why |
|---|---|---|
| **Pydantic AI** | **Chosen** | Reuses our tools and schemas unchanged, replaces the most hand-rolled code (output validation and retry, usage limits, request cap, usage accounting), covers the guards and provider breadth natively (including Ollama and vLLM), has the lightest install, and has first-class offline test models. |
| **LangGraph** | Not chosen | No code saved in Week 1. Its strength, durable pause and resume, is not needed under our design (below). It carries a silent crash-loss default, open checkpoint-integrity issues, about 41 dependencies including `langsmith`, and paid hosted features. |
| **ADK** | Not chosen | Works without a Google account, but requires `google-genai` types and `google-auth`, crashes on our datetime-bearing `ReportBody` when combining tools with `output_schema`, shares no caps across sub-agents, and its Runner/Session model is heavier than a function call. |
| **Hand-written loop** | Kept as a second engine | Fallback and baseline (`--engine raw`). |

No framework had a deal-breaker, so the choice was not forced. The deciding point is our design: remediation is a proposal written to a pending-actions file and approved out-of-band, never a run paused mid-flight, and runs are short, read-only and keyed by an explicit period, so crash recovery means "retry the window". That removes the two things LangGraph and ADK do best natively. This is an inference from the plan, so revisit it if either assumption changes.

### Costs and deviations of choosing Pydantic AI

- **Model access:** the plan said LiteLLM. Pydantic AI uses native `provider:model` strings, and `resolve_model` maps our `provider/model` form, so a model swap is still one config string. Its `LiteLLMProvider` only talks to a LiteLLM proxy, so the LiteLLM SDK is used only by the raw loop. Cost comes from Pydantic AI's own price data.
- **Added on top of the framework:** the partial report at the step cap, accept-after-two-rejections for invented IDs, a guard around Agent construction (the provider is resolved there, so a missing key crashed the CLI), and the one-time retry on connection errors.
- **Main risk is API churn.** 2.x renamed or removed options we touched (`history_processors=`, `instrument=`, `DBOSAgent`, provider names). Mitigations in place:
  - the version is pinned to `>=2.78,<2.79`, and upgrades are deliberate;
  - all framework use stays in `agent/pai_engine.py`, and tools, schemas, store, trace, prompts, signatures, graders and the CLI are framework-free;
  - the raw loop stays as a working second engine, and `tests/test_engine_contract.py` requires both engines to pass the same golden cases, so a forced switch means writing one more adapter of about 150 lines against passing tests;
  - anything stateful or policy-like (action policy, campaign memory, notifier, alert dedup) is our own interface, not a framework feature.
- **Triggers to revisit** (any one means re-running this comparison, most likely moving to LangGraph or Pydantic AI + DBOS): runs that last hours or span restarts; a human decision needed in the middle of a run; a real need for several cooperating agents; breaking changes arriving faster than we can absorb them; open-weight tool-calling failing under Pydantic AI but working elsewhere.

### Outcome with a real model (`claude-haiku-5-5`, dev set, code graders)

| Engine | Result | Cost | Tokens |
|---|---|---|---|
| Pydantic AI (default) | 13/13 on repeated full runs | about $0.07 to $0.075 per run, about $0.0055 per case | about 575K to 625K per run |
| Hand-written loop | 13/13 on one full run | about $0.087 | about 733K |

Per case: 3 to 5 model steps, about 13K tokens for a trivial window and up to about 90K for a hard one, because every step resends earlier tool results. A full run takes about 3 minutes of model time. Cost figures come from the provider's usage and the framework's price data and were not checked against a bill. Both engines ran against the same prompt and tools; one run for the raw loop means its token difference from Pydantic AI is only indicative.

What the framework made easy:
- Provider, typed output and the retry loop worked on the first live call; the output validator needed about 15 lines.
- The `Hooks` capability gave one trace event per model and tool call, with tokens, cost and latency.
- Our own argument models served as tool schemas, so there is one schema to keep in sync.
- `UsageLimits` gave a clean step cap, and `FunctionModel` made offline testing quick.

What got in the way:
- **Hidden concurrency.** The framework runs a step's tool calls in parallel, which our tools did not expect. This was the largest cost, and only a live run found it. Every future tool (state, files, a ticket or chat client) must be thread-safe.
- **Error handling is ours.** Connection errors, step-cap errors and output-retry exhaustion are three exception types, each needing its own branch.
- A start-up banner prints when an agent is built; set `PYDANTIC_AI_NO_BANNER=1` in anything that parses stdout.
- Names that move between releases, which is why the version is pinned.

## 6. Web UI (demo layer)

Built on top of `investigate()` so a live audience can see the agent work. Nothing in the agent, tools or graders changed for it.

- **Standard-library HTTP server and plain HTML/JS**, with no framework or build step: fewer things to install and keep current. Cost: no streaming (the page polls the run trace every 0.7 s) and hand-written routing.
- **"Now" is the end of the connected data.** Otherwise "last 6 hours" on a 2020 sample file would be empty. The page states the window it used and why. Rules parse the common phrasings (last N units, between X and Y, a date, yesterday, today). Only unmatched phrasing goes to a small model, and the page labels its answer "interpreted by the model". With no time given and no model reachable, the default is the last 6 hours, stated on screen.
- **A flexible file loader.** Parquet or CSV, as a file, folder or glob. Column names are matched with a few aliases, optional columns are filled with NULL, and errors say what is wrong. CSVs are read as text and cast by us, and an error names at most 5 columns. Raw nginx or Apache text logs are not parsed.
- **Local and read-only.** Binds to `127.0.0.1`, answers only to localhost Host headers (DNS rebinding), accepts JSON-only POSTs, opens only `.parquet`, `.csv` and `.tsv`, takes at most 200 files, and never writes. All DOM is built with `textContent`, never `innerHTML`, because log content is attacker-controlled (a test enforces it). Proposed actions are display-only.
- **Window cap of 500,000 requests.** Measured: `match_signatures` takes 8 s over 300K rows. Agent quality and cost at that size were not measured; the golden cases are 1 hour and at most 2,000 rows.
- **Demo data:** `demo/sample_logs.parquet`, 18,366 requests over 3 days with four campaigns at known times (listed in `demo/answer.json`) plus six harmless "scary" searches. IPs and times are synthetic, as in the golden set.
- **Checked live** with Haiku on the Pydantic AI engine: "last 6 hours" found both campaigns inside it (XSS and path traversal) with the right attacker IPs for about $0.006; "last two days" found all three campaigns inside that window, dismissed the harmless searches and a busy crawler, for about $0.009. One run each, so this shows the UI works end to end, not how accurate it is.

## 7. Known gaps and not verified

- **No held-out evaluation.** All reported scores are on the dev set, which was tuned once against this model.
- **One small model only.** A larger model and an open-weight model are Week 3. Open-weight tool-calling quality and prompt-injection behaviour are untested.
- **Weak benign background in the golden set** (mostly homepage hits). Revisit in Week 3 with other benign traffic.
- **No scheduler, no approval step.** Proposed actions are never executed; always-on monitoring is not built.
- **UI gaps:** no follow-up questions or memory, no approving actions, no streaming, no non-UTC time zones in questions, no raw access-log parsing.
- **Framework items not exercised:** Postgres-backed durability, Temporal or Prefect, Langfuse export (generic OpenTelemetry only), and a hard kill during an in-flight tool.
