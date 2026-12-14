# 0004. Blocking tools and one lookup for the whole plate

- **Status:** Accepted
- **Date:** 2026-12-04
- **Implemented in:** 0.1.0 (commits `dc66fbb`, `03f3ac0`, `d5092df`)

## Context

In a live session ADK runs function tools as non-blocking by default: the model keeps talking
while the tool runs, and the result arrives mid-speech. Live runs showed two failure modes:

- The model voiced a calorie guess before `lookup_nutrition` returned.
- Or it went quiet after the result arrived and never announced it.

The first attempt to make tools BLOCKING deadlocked, because ADK was driving `gemini-4-live` on
its old protocol and held tool calls until the turn ended ([ADR 0002](0002-adk-compat-shim-and-adk-pin.md)).
We reverted to non-blocking tools with an instruction ("say only 'Let me check that'"), which
reduced the early guesses but did not stop them.

The first `lookup_nutrition` priced one food per call. For a plate of three foods the model
made three calls and spoke after each result, so it answered several times per plate.

FoodData Central is a remote API. The shared `DEMO_KEY` returned HTTP 429 after about 30
lookups in an hour, and a slow or failing API kept the user waiting in silence once per food.

## Decision

- **Every tool is BLOCKING.** `build_agent` wraps each tool function in a `FunctionTool` with
  `behavior = types.Behavior.BLOCKING` (`blocking()` in `forkcast/agent.py`). The model waits
  for the result, then speaks once. This depends on the shim in ADR 0002. Tools added in the
  uplift are wrapped the same way.
- **One lookup per plate.** `lookup_nutrition(items: list[FoodPortion])` takes every food on
  the plate (name, grams, fallback kcal per 100 g) and returns per-food results plus
  `plate_kcal_low`, `plate_kcal_high` and one `confidence`.
- **Lookups run concurrently** (`asyncio.gather`), so a plate costs one round trip, not one
  per food.
- **Fail fast on FoodData Central.** The HTTP timeout is 2.5 s (was 4 s). After any failure
  (network error or non-200 status) the client skips FoodData Central for 5 minutes
  (`SKIP_AFTER_FAILURE`) and uses the model's estimates, marked low confidence.
- The instruction tells the model to say only something short like "Let me check that." while
  the lookup runs, and to announce the plate range once.

`tests/test_agent.py::test_tools_are_blocking`,
`tests/test_tools.py::test_plate_lookups_run_concurrently` and
`tests/test_nutrition.py::test_failure_skips_fdc_for_five_minutes` pin these.

## Consequences

- One announcement per plate, with the number from the lookup.
- A short silence while the lookup runs, bounded by the 2.5 s timeout.
- When FoodData Central is down or rate-limited, the user waits at most one timeout per
  5 minutes; during the skip every number is a low-confidence estimate.
- The model must list the whole plate in one call. If it calls once per food anyway, each
  call is still correct, but it may speak more than once.

## Alternatives considered

| Option | Why not |
|---|---|
| Non-blocking tools plus an instruction not to speak early | Tried (commit `3ecc315`); the model still spoke before the result or went quiet after it. |
| One lookup per food | The model answered after each food. |
| Non-blocking tools with response scheduling (`WHEN_IDLE`) | Not tried; the model would still be free to speak before the result arrives. |
| Longer timeout, no skip | Each failed lookup kept the user waiting; a rate-limited key fails every time for a while. |

## Revisit when

A model or ADK change makes non-blocking tools announce results reliably, or the silence during
a lookup becomes a complaint in live runs.
