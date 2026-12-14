# Telltale's own agent harness (H03)

Telltale watches other agents. It also runs an agent of its own: the **scanner**. The scanner is a LangGraph loop that:

1. discovers a repo's model and tool calls;
2. names them with an LLM;
3. plans and applies a patch;
4. verifies the patch in a sandbox, retrying in a fix loop;
5. commits the result on a branch.

Every LLM call it makes goes through one adapter, `telltale_core.llm` (D-07).

This folder documents the **harness** around that agent: the loop, its tools, its state, and the guards that keep a run bounded, safe and observable. None of these guards apply to the agents Telltale watches; those stay fail-open.

| Page | What it covers |
|---|---|
| this page | the harness diagram, every guard with its config key and test, cost and latency per run |
| [CONTEXT.md](CONTEXT.md) | what goes into each prompt and what is fetched on demand; how old steps are truncated; loop detection; what state persists across turns, and why |
| [FAILURE_ANALYSIS.md](FAILURE_ANALYSIS.md) | the golden run: failure categories, counts, fixes, before and after |

## The harness

![Harness](../images/harness.png)

```mermaid
flowchart TB
  subgraph Entry["Entry (confirmation gate)"]
    CLI["telltale scan --yes / prompt"]
    API["API / demo: explicit confirm"]
  end
  subgraph Loop["Scanner loop (LangGraph, RunGuard on every node)"]
    S[snapshot] --> D["discover ×8 (parallel)"] --> F[discover_fallback] --> A[aggregate] --> N[name]
    N --> P[plan] --> PA[patch] --> V[verify]
    V -- "failed, attempts < fix_attempts" --> PA
    V --> W["write (branch + commit)"]
  end
  subgraph LLM["LLM adapter telltale_core.llm"]
    Q["injection check<br/>(self prompt_injection)"] --> C["cost-cap check"] --> R["complete_structured:<br/>retry + backoff, schema + repair,<br/>typed errors"]
  end
  subgraph State["State"]
    CK[("checkpoints.sqlite<br/>per scan_id")]
    NC[("name_cache.json")]
    TT[(".telltale/ + branch<br/>+ telltale.yaml")]
  end
  subgraph Self["Self-telemetry (dogfooding)"]
    ST["self-trace: node, llm_call,<br/>file_read, tool_call spans"] --> SS["loop_detector · token_counter ·<br/>prompt_injection"]
  end
  Entry --> Loop
  F & N & P & PA -. tool output is untrusted .-> LLM
  Loop --- State
  Loop --> ST
  LLM --> ST
  SS -- "loop.repeat → stop" --> Loop
  W -- "asks first" --> Entry
```

- **The loop.** The graph decides the order of steps; the model never chooses the next node. Discovery runs in parallel; patch ⇄ verify is the only loop.
- **Tools.** The nodes call deterministic tools (tree-sitter, semgrep, LibCST, git, pytest, a smoke run) plus four kinds of model call: naming, the discovery fallback, planning, and parse mapping. The model itself gets no tools (`claude -p --tools ""`); it only returns JSON.
- **State.** Each run's LangGraph state is checkpointed under its scan ID. The durable outputs are the branch, `telltale.yaml` and `.telltale/` ([CONTEXT.md](CONTEXT.md)).
- **Guards.** Listed in the table below.

## Guards

Every value is a config key (`telltale.config.yaml` → `TELLTALE__HARNESS__*` → `--set harness.key=value`). The defaults follow DECISIONS.md "H03 briefing answers" Q4.

| Guard | Where | Config (default) | What happens | Test |
|---|---|---|---|---|
| Retries with backoff | `core/retry.py`, `llm.complete(retry=)` | `harness.retry_attempts` (3), `retry_base_s` (1) → `retry_max_s` (8), `retry_total_s` (30), `retry_jitter` | retries only retryable errors: timeouts, 429/5xx/529, connection errors, a killed `claude -p`. Each retry is logged and traced | `test_h03_t02_robustness.py::G1`, `B4` |
| Short backoff on the sensor path | `models/client.py` (decision service) | `harness.fast_retry_base_s` (0.05) → `fast_retry_max_s` (0.2) | retries network errors, 5xx and malformed bodies; a 4xx is not retried | `test_h03_t02_external.py` |
| Download retries | `server/demo/model_files.py`, `models/fetch.py` | `harness.retry_*` | retries network errors and 5xx; a 404 fails at once | `test_h03_t02_external.py` |
| Validated output | `llm.complete_structured` | `harness.repair_retries` (1) | the reply is checked against its JSON schema. An invalid reply gets one re-ask that includes the validation errors, then `LLMSchemaError` → rule fallback | `test_h03_t02_robustness.py::B2` |
| Typed, clean failures | `graph.py` (patch and verify nodes), `llm.py` | none | a killed git, pytest or `claude`, malformed data, or an empty result becomes a status with a reason (`failed`, `no_change`); no crash, no hang | `test_h03_t02_graph_failures.py` |
| Actionable errors to the model | `harness/errors.py` | none | errors that go back into a prompt are one line: what failed, where, what to do. Never a traceback or a work-dir path | `test_h03_t02_robustness.py::…actionable…` |
| Actionable stops to the caller | `harness/failures.next_action` | none | "no entry point" returns `next_action: retry_with_entry`, and the CLI prints the exact command | `test_h03_t01_failures.py`, golden case `h03_no_entry` |
| Step cap | `harness/guard.py` (`RunGuard`) | `harness.max_steps` (60), `max_node_visits` (10) | a clean stop at the next node: the reason, a partial report, nothing committed | `test_h03_t04_guardrails.py::G1` |
| Cost cap | `naming/budget.py` + `RunGuard` | `harness.max_cost_usd` ($1.00 per run) | no call is made that would pass the cap; the run stops cleanly. `claude -p --max-budget-usd` gets the remaining budget | `test_h03_t04_guardrails.py::G2` |
| Fix-loop cap | `graph.py` | `harness.fix_attempts` (3) | after N failed verifies: `needs_human`, nothing committed | M08 tests |
| Loop guard | `RunGuard.observe_attempt` + self `loop_detector` | `harness.loop_repeat_threshold` (2) | the same patch twice in a row stops the fix loop: "loop detected" | `test_h03_t03_context_loop.py::B1` |
| Context budget | `harness/context.py`, `naming/namer.py` | `harness.history_keep_last` (2), `history_token_budget` (1500), `prompt_excerpt_lines` (20), `prompt_excerpt_chars` (2500) | old fix-loop steps are summarised; excerpts are capped | `test_h03_t03_context_loop.py::G1` |
| Confirmation before writes | `harness/confirm.py`, `write` node | `--yes`; API `confirm`; the demo auto-confirms and says so | before the branch and commit, a preview (files, +/− lines, diff excerpt) and a question. Declined → no branch, no commit, the tree untouched. A non-interactive run without `--yes` refuses before doing any work | `test_h03_t04_guardrails.py::B1` |
| Untrusted tool output | `naming/prompt.py`, `budget.py`, `harness/selfwatch.py` | `harness.injection_policy` (`rule_names`) | repo text is data inside `<repo_data>`, and a system-prompt rule says never to follow it. Before each call, Telltale's own prompt_injection sensor checks that data. If it is flagged, the call is not sent, rule names are used, and the run reports the injection | `test_h03_t04_guardrails.py::B2` |
| Self-telemetry | `harness/selfwatch.py` | `harness.self_sensors` (true) | the self-trace (node, llm_call, file_read and tool_call spans) runs through loop_detector, token_counter and prompt_injection. Model-call spans nest under their node span and carry the scan ID | `test_h03_t05_*.py` |

Each run writes `<work_dir>/reports/<scan_id>.harness.json`, which holds:
- guards, caps and visits;
- the stop reason;
- the retry policy;
- how the write was confirmed;
- `next_action`;
- injections;
- costs by node and by model;
- self-sensor findings.

The self-trace is at `<work_dir>/selftrace/<scan_id>.jsonl`. `telltale scan` prints one line, for example `harness: steps 15/60 | cost $0.012/$1.00 | llm calls 4 (retries 0, repairs 0) | 9.5s | write: --yes`.

## Cost and latency per run

| set | profile | runs | avg cost | p95 cost | avg latency | p95 latency | LLM calls | tokens in / out |
|---|---|---|---|---|---|---|---|---|
| 25 golden repos | before | 25 | $0.0088 | $0.0160 | 13.1 s | 30.5 s | 33 | 89,915 / 10,133 |
| 25 golden repos | after | 25 | $0.0080 | $0.0157 | 12.6 s | 27.2 s | 33 | 89,906 / 10,126 |
| 4 demo targets | before | 4 | $0.1039 | $0.2279 | 101.0 s | 281.0 s | 11 | 96,496 / 12,296 |
| 4 demo targets | after | 4 | $0.1138 | $0.3505 | 532.3 s | 2013.8 s | 11 | 158,317 / 14,746 |
| all 29 | before | 29 | $0.0219 | $0.1437 | 25.2 s | 90.8 s | 44 | 186,411 / 22,429 |
| all 29 | after | 29 | $0.0226 | $0.0857 | 84.3 s | 88.0 s | 44 | 248,223 / 24,872 |

By node, and why the two demo targets dominate p95: [FAILURE_ANALYSIS.md](FAILURE_ANALYSIS.md#cost-and-latency-per-run).

Source: `evals/data/h03/summary.json` (`uv run python -m telltale_evals.h03_golden report`). How the run works: [FAILURE_ANALYSIS.md](FAILURE_ANALYSIS.md).
