# Decision log

Dated choices and the reasons for them. Newest at the bottom.

## 2026-12-03: Problem choice: government-scheme eligibility helper

Picked over ~100 brainstormed ideas because it has social impact, needs no real
data (scheme rules are public; citizens are invented), and gives all three weeks
something to do: Week 1 the agent, Week 2 the runtime around it (RAG over
official pages, language output, guards), Week 3 evals with a crisp ground truth
(the eligible set is a deterministic function of the profile).

## 2026-12-03: Rules-first, LLM only extracts and explains

Options considered:

- A. Deterministic rule engine over a scheme dataset; the model only turns
  text into a profile and turns matcher output into a reply.
- B. Let the model read scheme descriptions and decide eligibility itself.
- C. RAG over myScheme.gov.in and let the model reason over retrieved text.

Chose A. Eligibility is a policy decision, and a wrong "you qualify" costs the
citizen a wasted trip. With A every answer is explainable (the failing or unknown
field is recorded), evals are exact-match, and hallucination is structurally
impossible for the eligibility list. B and C are kept for Week 2 as a layer
for nuance, not as the decider.

## 2026-12-03: Framework: LangGraph

Shortlist from the bootcamp's three options, judged against this problem's
needs (conditional branching on state, explicit typed state, structured
output, swappable provider):

| Framework | Decision | Reason |
|-----------|----------|--------|
| LangGraph | Chosen | A `StateGraph` with typed state and one conditional edge is the whole agent. `with_structured_output` works across providers. Checkpointers and RAG integrations are there for Week 2. |
| Google ADK | Not chosen | Tool-centric loop and Gemini-first. Our only "tool" is a pure function over state, and the provider had to stay swappable. |
| Mastra | Not chosen | TypeScript. The rule engine, pydantic models and pytest suite were faster to write in Python. |

Honest note: the week went to the rule engine, dataset and tests, so the
other two were judged on their docs, not spiked, and no raw loop was
hand-rolled first. What a hand-rolled loop would have had to manage is
visible in the graph anyway: message history, the ask-turn counter, the
"done" flag, and structured output parsing. Those are the parts LangGraph
took over.

## 2026-12-03: Three-state matching with `maybe`

A missing fact must not read as a failed rule. Each scheme is `eligible`
(all rules pass), `maybe` (nothing failed, something unknown) or
`not_eligible` (a rule failed). `any_of` groups pass if any branch passes and
fail only if every branch fails. The agent asks only about fields that would
resolve a `maybe` that is one or two answers away, at most three questions per
turn and four ask turns in total, so the citizen is never interrogated.

## 2026-12-03: Curated JSON dataset instead of live scraping

myScheme.gov.in is JavaScript-rendered with an undocumented API. Curating 33
central schemes into `data/schemes.json` with an official `source_url` per
scheme took an afternoon, is testable (the validator rejects rules on unknown
profile fields and schemes without a source), and keeps benefit amounts in data
rather than prompts.

## 2026-12-03: Structured output via JSON schema, every field nullable

Forced tool calls are rejected by some Claude models, so the extractor uses
`with_structured_output(..., method="json_schema")`. Strict schemas push the
model to emit every field, which nudged it to fill unstated booleans with
`false`; every field now carries "must be null unless the citizen clearly
stated it" in its description, and free-text fields like occupation are enums
so "weaver" cannot silently fail the artisan rule.

## 2026-12-04: Provider: Gemini free tier, Claude ready

OpenAI was ruled out (no access to the needed model). Claude API had no
credits on the account. Gemini's free tier works, so `make_llm()` picks
Gemini when `GOOGLE_API_KEY` is set and Claude otherwise. `gemini-3.5-flash`
is capped at 20 requests a day on the free tier, which the 11-persona check
exceeds, so the default is `gemini-3.5-flash-lite` with a 4 s pause between
personas and retry-with-backoff on 429. A paid key will be requested through
the company before Week 3.

## 2026-12-04: Pass the full conversation on every turn

A whole-branch review found the CLI passed only the new message to
`graph.invoke`, so the extractor never saw the question it had just asked and
"yes" / "no" replies went nowhere. Fixed by passing the full history each turn
(no checkpointer yet; `MemorySaver` with a `thread_id` is the Week 2 option).
The unit tests had not caught it because they built the history themselves.

## 2026-12-04: Per-run step trace

Every run records each model call (node, model, latency, input and output
tokens) and each rule-engine call (profile fields known, eligible / maybe /
not-eligible counts) to `traces/<timestamp>.jsonl`, and prints a one-line
summary per step at the end of the run. Written as a LangChain callback plus a
direct log call in the match node, so it works for any provider.

## Week 1 reflection

What LangGraph made easy: the state model, the conditional edge, swapping
providers, and testing the graph with a stub model. What got in the way:
`add_messages` does not persist across `invoke()` calls without a checkpointer
(see above), and the provider wrappers differ in small ways (content as a list
of blocks on Gemini, no `temperature` on some Claude models). Both were
one-line fixes once found, but each cost an hour of confusion first.
