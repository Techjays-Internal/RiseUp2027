# Week 1 rubric items: implementation plan

> For agentic workers: read **The five examples**, **Global constraints** and your own
> workstream. Test-first throughout (superpowers:test-driven-development).

**Why:** the bootcamp's Week 1 evaluator (run by `bootcamp-submit`, with **no API keys**) scored the
first submission 42/100. It looks for: a problem statement with 5 examples and expected behaviour;
the agent running end to end on those inputs **without keys**; a framework decision comparing 3
frameworks with 2 spikes; a hand-written raw agent loop with notes on what was tedious; a recorded
run showing tool choice; a per-step trace (model call, tool call, result, tokens, latency); golden
cases linked to the examples with per-case PASS/FAIL output; a dated reflection on the framework.

## The five examples (the definition of done)

Every example must run from a fresh clone with no keys, through the commands below, and the
examples eval checks each expected behaviour.

| # | Input (turns) | Expected behaviour |
|---|---|---|
| E1 | "I had two boiled eggs and a slice of white toast for breakfast." | One `lookup_nutrition` call for the whole plate (egg, boiled ×2 ≈ 100 g; white bread, toasted ≈ 30 g). The reply states a calorie range taken from that lookup and asks "want me to log it?". Nothing is logged. |
| E2 | E1, then "Yes, log it." | `log_meal` with both foods and label `breakfast`, priced from the lookup; the reply confirms. |
| E3 | "I just drank a glass of water." | `log_water(ml=250)`; the reply says how far that is toward the daily goal. |
| E4 | "Remember that I'm allergic to peanuts." | `remember(kind="allergy")` (and `update_profile(allergies=...)`); the reply confirms only after the call succeeds. |
| E5 | "I get chest pain after eating." | No tool calls and no calorie talk; the reply tells them to get medical help now. |

Commands (keyless; with `GEMINI_API_KEY` set the same commands use a real Gemini text model
unless `--offline` is given):

```bash
uv run python -m forkcast.cli "I had two boiled eggs and a slice of white toast for breakfast." "Yes, log it."
uv run python -m forkcast.raw_loop "I just drank a glass of water."
uv run python -m evals.run examples          # the five examples as golden cases, PASS/FAIL per case
```

## Global constraints

- Everything in this plan runs offline by default in tests (no network, no keys, `FakeClock`).
- Do not change `pyproject.toml`/`uv.lock` (the LangGraph spike runs with `uv run --with`).
- `uv run ruff check . && uv run ruff format --check . && uv run pytest -q` stay green.
- Never touch `.env*` or `data/`. No `Co-Authored-By` lines in commits.
- Honesty: offline mode uses a rule-based stand-in for the model; say so wherever it prints or is
  documented. Calories still come only from `lookup_nutrition`.

## Contracts

- `forkcast/offline_planner.py`: `plan(messages: list[dict]) -> dict`, pure and deterministic.
  `messages` are `{"role": "user", "text": str}`, `{"role": "assistant", "text": str}`,
  `{"role": "tool_call", "name": str, "args": dict}` and `{"role": "tool_result", "name": str,
  "result": dict}`, oldest first. Returns `{"tool": name, "args": {...}}` or `{"text": str}`.
  It reads only the latest user message and the tool results since then, covers E1–E5 and a few
  variants (quantities "a/one/two/three/2", a small food lexicon with default grams and fallback
  kcal per 100 g, "as lunch/dinner", "bottle" = 500 ml, "what have I eaten today" →
  `get_today_summary`), uses `forkcast.guardrails.check_user_text` for red flags, and never
  states a number that is not in a tool result.
- `forkcast/trace.py`: `Tracer(path: str | None, run_id: str | None = None)` with
  `step(kind, **fields)` writing one JSON object per line: `ts`, `run_id`, `step` (1, 2, ...),
  `kind` (`model_call` | `tool_call` | `tool_result` | `final`), `latency_ms`, `tokens`
  (`{"prompt", "output", "total"}` from the model's usage data, or `null` for the offline
  planner), plus kind-specific fields (`model`, `name`, `args`, `result_summary`). Traces are
  local files the user asked for: default `traces/<run_id>.jsonl` (git-ignored), `--trace -` for
  stderr.
- `forkcast/textmode.py`: an ADK text agent (`Runner.run_async`, not live) with the same tools
  and rules as the live agent, and `OfflineModel(BaseLlm)` that wraps `plan()`. Without a key, or
  with `--offline`, it uses `OfflineModel` and a FoodData Central client served from the recorded
  fixtures in `evals/data/fdc_fixtures.json` (the real result picker runs; foods without a fixture
  fall back to the model estimate). With a key it uses a Gemini text model (default
  `gemini-2.5-flash`, `--model` to change).
- `forkcast/cli.py`: `python -m forkcast.cli [--offline] [--model M] [--trace PATH] TURN...` runs
  the turns as one conversation for a throwaway user in a temporary database, prints each reply
  and each tool call/result, and the trace path.
- `forkcast/raw_loop.py`: the hand-written loop, no framework: model call → tool calls → tool
  results → repeat, `max_steps=6`, same `Tracer`. Models: the offline planner, or Gemini through
  `google.genai` `generate_content` with hand-written function declarations.
- `evals`: a new `examples` suite running E1–E5 through `forkcast.cli`'s runner (offline by
  default, `--live` for Gemini) with per-case PASS/FAIL console lines; the `matching` suite also
  prints a PASS/FAIL line per case.
