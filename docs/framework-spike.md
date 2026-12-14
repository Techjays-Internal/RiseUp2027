# Framework spike: LangGraph vs the OpenAI Agents SDK

## Shortlist

| Framework | Spiked? | Why |
|---|---|---|
| LangGraph | Yes, in use (`agent/graph.py`) | Explicit nodes and edges map one to one onto our raw loop, and the model call stays in our own adapter. |
| OpenAI Agents SDK (`openai-agents`) | Yes, this spike (`spikes/agents_sdk_demo.py`) | Smallest agent loop on an OpenAI-compatible endpoint, which is what subAPI offers. |
| Pydantic AI | No | Typed output would replace our JSON parse and schema check, but it is a third loop to keep in step; noted for later. |

## What was built

`spikes/agents_sdk_demo.py` (128 lines with docstrings and comments) runs the demo agent on
the SDK's `Runner`, against subAPI at `http://127.0.0.1:8787/v1` with the repo's model
(`claude-opus-5-5`). It reuses, unchanged: the system prompt (`agent/prompts.py`), the three
tool schemas, `run_tool` with its argument checks and limits (`agent/tools.py`), and the
answer schema and guardrails (`agent/output.py`). Only the loop is the SDK's. The SDK lives in
its own venv (`spikes/requirements-spike.txt`), not in `requirements.txt`.

## Findings

Question "Weather in Chennai on 2026-11-20?" as of 2026-11-18, on subAPI, 12 Dec 2026.

| | Agents SDK spike | Graph engine (`agent.cli --engine graph`) |
|---|---|---|
| Runs | 3 (first failed, see below) | 1 |
| Loop code | 128 lines, one file | 85 (`graph.py`) + 395 shared (`core.py`) |
| Model calls | 3 and 3 | 3 |
| Tool calls | 3 (forecast, past errors, similar days) | 3 (same) |
| Input / output tokens | 12,825 / 954 and 12,841 / 1,024 | 12,782 / 1,261 |
| Latency | 14.2 s and 14.8 s (whole run) | 16.7 s in the run, 19.1 s with process start |
| Answer schema | Passed both times | Passed |
| Guardrail changes | None | None |
| Corrected tmax / tmin / rain | 31.8 / 22.8 / 0.0 both times | 31.8 / 22.9 / 0.0 |

The two engines agree to 0.1 C on the same evidence; the token counts match within 1 %.

**Easy.** Wrapping our tools took one `FunctionTool` per schema, with no change to the tools.
The SDK sends parallel tool calls and returns usage per model call (`raw_responses`).

**In the way.**
- *Strict schemas.* The SDK sends `function.strict=true` by default and subAPI answers 400
  ("strict native function calling is unavailable"). That cost the first run. `agent/llm.py`
  already drops `strict`; the spike now sends `strict_json_schema=False`.
- *Tracing.* The SDK's tracing uploads to OpenAI's platform, so it is turned off; per-call
  latency and our JSONL trace (`agent/trace.py`) would have to be rebuilt with run hooks.
- *JSON answer repair.* The SDK returns free text. Schema check and guardrails are called by
  hand after the run, and there is no repair turn: a bad answer is reported, not retried.
  `output_type=` could help, but it relies on structured output the gateway emulates.
- *Limits and loop guards.* The SDK has only `max_turns`. Our tool-call, token, wall-clock
  and repeat-call guards (`agent/guards.py`) do not apply in the spike.
- *Two-engine parity.* The eval runner and the UI take `raw` or `graph`; a third engine would
  need its own trace and `AgentResult` before `evals.run_evals` could compare it.

## Conclusion

Keep LangGraph. The SDK gets to a working answer in fewer lines, but only because it skips
what the graph engine shares with the raw loop through `agent/core.py`: the repair turn, the
run limits, the trace and the eval hooks. Adding those back would cost more than the graph
does today, and it would tie the loop to OpenAI's tool-call and tracing defaults, which
subAPI only partly supports. The spike stays in `spikes/` as a reference.
