# Decisions

Short records of the choices that shaped the agent: what was decided, what else was
considered, and the evidence. Newest first.

## D3. Run the eval through the same graph the person uses (Week 1)

**Decision:** the eval calls `TriagePipeline`, which runs the LangGraph graph without the
review pause, rather than calling the model directly.

**Why:** Week 2 adds tools and guardrails as graph nodes, and Week 3 measures what they add.
If the eval bypassed the graph, those additions would never be scored.

**Evidence:** `tests/test_graph.py::test_eval_through_the_graph_scores_100_when_the_model_returns_gold`;
`results/20261204-162345_claude-opus-5-5_v1_subapi.md` (15/15 through the graph).

## D2. Structured outputs, not a forced tool call or free-text JSON (Week 1)

**Decision:** one `messages.parse` call with a Pydantic schema (`TriageResult`).

**Why:** every answer is either a validated record or an explicit error (refusal,
`max_tokens`), so there is no JSON clean-up code. Claude Opus 5.5 rejects forced `tool_choice`,
which rules out the older "force a tool to get JSON" pattern. The same schema is passed through
SubAPI, so both backends return the same shape.

**Evidence:** `src/triage/agent.py`, `src/triage/subapi.py` (`SCHEMA`), `tests/test_subapi.py`.

## D1. LangGraph as the framework (Week 1)

**Decision:** LangGraph, with the graph `triage → check → review`.

**What the product needs from a framework:** the agent never acts on its own. A person must
accept, edit or reject every record. That calls for a flow that can **pause mid-run, hold its
state, and resume** with the person's decision, plus a clear place to add steps later.

| Option | For | Against | Verdict |
|---|---|---|---|
| **LangGraph** | `interrupt()` and a checkpointer give the review pause and resume out of the box. Nodes are plain Python, so the model call stays ours and the model swap stays one argument. Week 2's tool and guardrail steps become nodes in the same graph. | One more dependency, and some ceremony for a three-step flow. | **Chosen** |
| Plain SDK loop, no framework (the first plan) | Smallest, nothing to learn. | Pausing for a person and resuming means writing our own state store and resume logic. Off-theme for Week 1. | Rejected |
| Google ADK | Strong agent and tool model. | Built mainly around Gemini; Claude runs through an adapter. | Rejected |
| Mastra | Good workflow and suspend/resume primitives. | TypeScript, and the rest of the project (scorer, evals) is Python. | Rejected |

**What it cost:** LangGraph runs a node again from the top when it resumes after an interrupt.
So saving the decision happens outside the review node (in the CLI and UI), not inside it.

**Not done:** we did not build the same agent in two frameworks and compare scores. The choice
rests on the pause-and-resume requirement, not on a benchmark.

**Evidence:** `src/triage/graph.py`; `tests/test_graph.py::test_review_graph_pauses_with_the_record_and_resumes_with_the_decision`;
`uv run triage graph` prints the graph; `uv run triage review w1-011 --backend subapi` and the
UI's Flow screen show the pause live.
