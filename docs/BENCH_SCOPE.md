# Agent Bench Kit: scope (reuse what exists, build the gaps)

Extends [STRATEGY.md](STRATEGY.md) and [WEEK3_SCOPE.md](WEEK3_SCOPE.md). Web findings below come from search
snippets only (Dec 2026) and must be verified before we cite them.

## Positioning

Not "another framework league table" (several exist and rankings shift with task and model). Our claim:
**one reusable kit that scores any agent stack on accuracy, cost, trace quality and harness robustness,
measured on the client's own workload with planted ground truth.** GST recon is the worked example.

## Reuse vs build

| Piece | Reuse (verify first) | Build ourselves |
|---|---|---|
| Fault types and scenarios | ReliabilityBench (timeout, rate limit, partial response, schema drift), ToolMisuseBench (budgets), Agent Reliability Lab (scenario files + runner), AgentCheck (12 fault types, MCP-based) | Fault wrapper that sits in our shared tool layer so it works the same for every framework |
| Injection/safety tests | HarnessAudit-Bench ideas | Our injection fuzzer against GST tool output (answer-key based) |
| Trace backends | Langfuse / Phoenix / OTel GenAI conventions (check their docs) | Uniform local JSONL schema + adapter per framework + completeness rubric |
| Framework adapters | each framework's own SDK | Thin adapters returning one `RunResult` |
| Accuracy ground truth | none fits GST | Generator + answer key (exists), seed sweeps, metamorphic tests |
| Scorecard and report | none found that combines these | Scoring script + HTML report with trace waterfall |
| Framework overhead | none found | Scripted fake-model run to isolate framework time |
| Bench self-check | none found | Deliberately break an adapter; scorecard must drop |

## Build order

1. **Contract:** `RunResult` + shared tool layer (existing `Toolkit`) + fault-injection wrapper around it.
2. **Adapters:** raw loop, plain code (exist or trivial), LangGraph (exists), OpenAI Agents SDK (spike exists),
   PydanticAI. Then Google ADK and CrewAI; log wiring effort as a finding.
3. **Faults:** pick 6-8 scenarios from the reused suites (timeout, empty result, malformed JSON, schema drift,
   injection in tool output, forced loop, budget cap, crash then resume).
4. **Scores:** accuracy (answer key), cost/tokens, latency (end-to-end and scripted-model overhead),
   fault pass rate, trace completeness, control features, setup effort. 3 runs for variance.
5. **Report:** scorecard + side-by-side trace waterfall; can-it-fail check; dated, version-pinned.
6. **Package:** repo template + `AGENT_FIT.md` so the next client project starts from it.

## Guardrails

- Same model, prompt, tools and step cap for every framework (fairness).
- Start small: 3 frameworks, 1 task, 2 models; widen only after the scorecard works.
- Licences of reused suites checked before copying anything into the repo.
- Size runs to the gateway quota.

## Open checks

- Which reused suites install and run offline without extra API keys.
- Whether Inspect AI / Langfuse / Phoenix already cover trace scoring or fault injection (not verified).
- Gateway behaviour for parallel tool calls and image inputs.

## Model matrix: agent models and judge models (added)

Two separate axes, both configured through `.env`-style names (one config string per role, as in `config.model_for`):

| Axis | Purpose | Examples to cover |
|---|---|---|
| **Agent model** | which model runs the agent; builds the cost-vs-accuracy frontier | small (Haiku-class), large (Sonnet-class); optionally one non-Anthropic or open model through an OpenAI-compatible endpoint |
| **Judge model** | which model grades what code cannot check (usefulness, tone, explanation quality) | at least two different judges, never the same model as the agent under test |

Rules for judges:
1. **Code checks first.** The judge only scores what code cannot (explanation quality), so judge noise touches few cases.
2. **Judge differs from agent** (avoids self-preference bias); report which judge graded which run.
3. **Calibrate against humans:** 15-20 hand-labelled answers; record agreement per judge; keep the rubric fixed once chosen.
4. **Cross-judge agreement:** run two judges, report how often they agree; disagreements go to a human review list.
5. **Cost:** judge runs only on cases that passed the code checks, and use the smaller judge when agreement allows.
6. **Order/length bias check:** for any pairwise comparison, swap A/B order and compare.

Report adds a judge table (judge, agreement with human labels, cross-judge agreement, cost per 100 cases) and
the agent-model frontier (accuracy vs cost vs latency per model per framework).

## Existing eval tools and judge models: plug in, don't compete (added)

Verified only from search snippets; check licences, hosting needs and versions before use.

| Option | What it is | How we use it |
|---|---|---|
| MLflow GenAI (Databricks docs) | `mlflow.genai.evaluate` with predefined judges (relevance, safety, groundedness, correctness) on Databricks-hosted models; also wraps 50+ DeepEval and RAGAS metrics as scorers | Optional scorer backend; hosted judges likely need a Databricks workspace |
| DeepEval | Pytest-style LLM test framework; has agent metrics (plan quality, step efficiency) | Candidate for trajectory/step-efficiency metrics instead of writing our own |
| RAGAS | RAG-specific metrics | Only if we add RAG (GST law retrieval) |
| Prometheus 2 | Open 7B / 8x7B evaluator model, public weights | Local, free judge candidate for the "different judge" slot |
| Glider (Patronus), Luna-2 (Galileo) | Small commercial evaluator models; Glider openness unclear, Luna-2 proprietary | Benchmark against our judges only if licences allow |
| promptfoo, Inspect AI | Not covered by our search | Check before deciding; both are common eval harnesses |

Design consequence: our judge interface is **pluggable** (`judge(case, answer) -> score + reason`), with
backends: Claude models via the gateway, Prometheus 2 locally, and MLflow/DeepEval scorers. We keep our own
code graders and answer-key checks as the core, and report each backend's agreement with the hand labels.
Privacy note: hosted judges send client text to a third party; prefer local or in-gateway judges for real client data.
