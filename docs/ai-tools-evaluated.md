# AI tools & models evaluated — Product & Design (W1)

Two separate tool choices were in scope this week: how to **generate the
synthetic dataset**, and which **model** powers the ranking agent. Evidence
for both is in the running code, not just this writeup.

## 1. Synthetic dataset generation

The dataset (`backend/app/coverage/seed.py`) needed to be richer than a
one-table mock: sales officers, territories, 6 months of per-product
performance, training-session history, and assessment/evaluation scores —
while staying **reproducible** (same output every run, so the golden-fixture
tests and the one-command demo are deterministic; see `data_dictionary.md`).

| Option | Evaluated as | Verdict |
|---|---|---|
| **LLM-generated dataset** (ask an LLM to invent rows) | Would produce more "naturalistic" variation in names/notes | Rejected for this week: non-deterministic by default (two runs diverge unless every output is cached), adds a network/cost dependency to something that should work with zero external calls, and doesn't actually need creative writing — the signal that matters is the *shape* of the data (score distributions, overlaps between certified products and territory needs), which a seeded RNG controls more precisely than a prompt would. |
| **Faker library** | Realistic names/addresses with a seed | Rejected to avoid an extra dependency for a problem solved just as well by small static name lists (`FIRST_NAMES`/`LAST_NAMES` in `seed.py`) combined with `random.Random(SEED)` — "right fit": one more package earns nothing here. |
| **Hand-written Python generator with a fixed seed** (chosen) | Full control over every distribution (score bands, overlap rates, load values) and byte-identical output across runs | Selected. `SEED = 42`, `REFERENCE_DATE` fixed — verified reproducible by reseeding and reusing the same shortlist order across every test/demo run (see `tests/test_coverage_pipeline.py::test_shortlist_is_deterministic`). |

## 2. Ranking model

The original W1 plan used **subAPI** (a local OpenAI-compatible gateway over
a Claude/Codex CLI subscription — no paid key needed). Mid-week this was
revisited (see `PRD.md` §5a decision log) in favor of a **real OpenAI model**
(`gpt-4o-mini` by default, configurable via `OPENAI_MODEL`), using a key
already available in an existing project's environment.

| Option | Why considered | Why decided against / for |
|---|---|---|
| **subAPI → local Claude/Codex subscription** | Zero marginal cost, no external key management | Not chosen as the primary path this week — a deliberate, explicit tradeoff (see decision log) to validate against a real hosted model's structured-output behavior. Still wired as the generic chat demo's path (`backend/app/agent.py`) and remains the W2 self-hosted-model direction. |
| **Gemini** | Already used elsewhere in a prior project (`elevetr`) for voice/classroom | Rejected for the *decision* model specifically — Gemini stays reserved for voice-only use per the hybrid model-routing design; using it here would blur that boundary and doesn't fit the "open model on our own infrastructure" story planned for W2. |
| **Real OpenAI API (`gpt-4o-mini`)** (chosen) | Fast, cheap, strong JSON-mode structured output support, already-available credential | Selected for W1. Explicitly **not** required for the system to run: the agent's bounded retry + deterministic fallback (`graph.py`) means a missing or invalid key degrades gracefully to a transparent, labeled fallback ranking rather than failing the pipeline — verified in `tests/test_coverage_pipeline.py::test_graph_falls_back_after_max_retries_on_malformed_output`. |

## Net evaluation criterion

For both choices, the deciding factor was the same: **does the tool make the
system's behavior easier to verify and reproduce, or harder?** Hand-written
seeded generation and a model with an explicit, tested fallback path both
pass that test; an LLM-generated dataset or a hard dependency on one specific
live API would not have.
