# Agent framework comparison

Three implementations of the exact same task — rank shortlisted candidates,
retry on malformed output, decide recommend-vs-hold — built to answer one
question with evidence instead of assertion: **was LangGraph actually the
right call, or just the first thing reached for?**

- `langgraph_variant.py` — thin wrapper around the real, production
  `backend/app/coverage/graph.py`. Nothing duplicated; this file exists only
  so the comparison harness can call it through the same interface as the
  other two.
- `thin_loop_variant.py` — the same task with **no framework at all**: a
  plain `for` loop, `try`/`except`, `if`/`else`.
- `pydantic_ai_variant.py` — the same task using **PydanticAI** — the
  specific alternative named in `docs/framework-choice.md` and in the
  colleague's AP-agent story this comparison was modeled on.

## Why a separate venv (`backend/variants/.venv`)

Installing `pydantic-ai` into the main `backend/.venv` pulled in a newer
Starlette that broke FastAPI (`Router.__init__() got an unexpected keyword
argument 'on_startup'`) — confirmed by actually running it, not assumed.
Recovered by uninstalling and pinning Starlette back. Every file under
`backend/variants/` runs against its **own** venv from then on, so an
experiment can never again risk the submittable backend. Run everything in
this directory via:

```sh
cd backend/variants
source .venv/bin/activate
python3 compare.py
```

## What the comparison actually measures — and what it can't, here

This sandbox blocks outbound calls through the OpenAI SDK's transport (see
`backend/evals/README.md` — the same constraint hit everywhere else in this
project). So `compare.py` cannot produce real **live-model ranking quality**
differences between frameworks; that would need the user to run it
themselves outside this sandbox with a working key.

What it *can* measure, and does: all three variants receive the **identical
canned model response** for each of the 8 eval cases from `backend/evals/`,
so any disagreement is a bug in one variant's retry/validation/hold
plumbing — not a smarter or dumber model.

## Result (2026-12-05)

```
  langgraph    8/8 cases correct
  thin_loop    8/8 cases correct
  pydantic_ai  8/8 cases correct

  Disagreements: none.

  Lines of code for the actual ranking+retry+hold logic:
    langgraph    199  (graph.py — includes LangGraph's node/edge wiring)
    thin_loop     81  (thin_loop_variant.py)
    pydantic_ai  106  (pydantic_ai_variant.py)
```

**Honest reading: on identical mocked input, all three are equally
correct, and the LOC gap is modest.** If "produces the right answer on these
8 cases" were the only bar, the thin loop wins on brevity. The case for
LangGraph was never about these numbers — it's about what happens as the
flow gets more states. Concretely, in `graph.py`:

- The retry cycle is a **named, inspectable graph edge** (`rank → rank`,
  gated by `route_after_rank`), not a loop counter buried in a function body.
  `thin_loop_variant.py` reproduces this correctly here, but as the number of
  states grows, each new branch is another `if` deep inside one function
  instead of another edge in a diagram you can read.
- **Hold** is a distinct node (`decide` routing to a real branch), not a
  return value one of several code paths happens to produce. This matters
  more as more branches get added (e.g. the swap-vs-train agent being built
  next) than it does for one hold/recommend binary.
- PydanticAI's real advantage — declarative field validation
  (`RankingEntry`'s `Field(ge=0, le=1)` vs. `validate_ranking()`'s ~25 lines
  of manual checks in `app/coverage/llm.py`) — is real and visible in the
  106-line count, but it doesn't natively express the retry-cycle or
  hold-as-a-branch any more tersely than plain Python; `pydantic_ai_variant.py`
  still hand-writes that loop.

So: the right-fit argument holds, but it's a **structural clarity /
future-extensibility** argument, not a raw-performance one — and this
comparison is the evidence for saying that precisely instead of asserting it.

## What a formal eval framework would add (not integrated — noted honestly)

"Try evaluation frameworks" was part of the ask. Scoped out of this pass
given time, rather than rushed: tools like LangSmith's dataset/evaluator
primitives or DeepEval would add (a) a hosted, shareable results UI instead
of a markdown table, (b) built-in LLM-as-judge scoring for free-text
rationale quality (our harness only checks structured fields — decision,
assigned_so_id — not whether the rationale text is *good*), and (c) regression
tracking across prompt versions out of the box, which `backend/evals/history.jsonl`
(added this session, see `devops-agent/`) now does manually. Worth a follow-up,
not done here to avoid a second late, rushed dependency install.
