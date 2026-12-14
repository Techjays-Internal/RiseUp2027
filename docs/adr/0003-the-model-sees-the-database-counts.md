# 0003. The model sees, the database counts

- **Status:** Accepted
- **Date:** 2026-12-04
- **Implemented in:** 0.1.0 (commits `3b835db`, `6086c11`, `d364923`, `dc66fbb`); extended in the
  uplift

## Context

A language model can name a food and guess its portion reasonably well. Its calorie numbers
are another matter: they vary between runs and cannot be traced to a source. Two things went
wrong in the first live runs:

- With the live default (non-blocking tools) the model voiced a calorie guess before
  `lookup_nutrition` had returned.
- The first `log_meal` took `kcal_low` and `kcal_high` from the model's arguments, so a logged
  meal could carry numbers the model made up or mis-copied.

Portion size from a camera is an estimate, so a single precise number would overstate what we
know.

## Decision

The model identifies foods and estimates grams. Code computes every calorie number.

- `NutritionClient.lookup(food, grams, fallback_kcal_per_100g)` in `forkcast/nutrition.py`
  takes kcal per 100 g from USDA FoodData Central when a result passes the matching rule
  ([ADR 0005](0005-fooddata-central-matching-rule.md)). Otherwise it uses the model's own
  per-100 g estimate, which the model must supply with every food.
- `kcal_range()` turns that into a range: `kcal_per_100g × grams / 100`, then
  **±15 %** (`MATCH_SPREAD`) for a database match or **±30 %** (`FALLBACK_SPREAD`) for a model
  estimate, each bound rounded to the nearest 10.
  - Match: chicken biryani, 300 g at 180 kcal/100 g = 540 kcal, spoken as **460 to 620**.
  - Estimate: 300 g at 200 kcal/100 g = 600 kcal, spoken as **420 to 780**.
- Every result says where it came from: `source` is `fooddata_central` (confidence `high`, with
  `fdc_id` and `matched_name`) or `model_estimate` (confidence `low`).
- `lookup_nutrition` adds the plate up in code (`plate_kcal_low`, `plate_kcal_high`); the plate
  is `high` confidence only if every item matched.
- `log_meal` accepts only food names and grams. `MealItem` has no calorie fields
  (`test_meal_declarations_have_no_calorie_fields` in `tests/test_tools.py`, for `log_meal`
  and `update_meal`). Calories are recomputed from the last
  lookup of each food, scaled to the logged grams; a food that was never looked up is refused
  and nothing is saved.
- Meals are stored as a range with a confidence. The Today panel tags low-confidence meals as
  "estimate".
- The agent instruction says to speak the plate range, never a single number, and to call a
  low-confidence result a rough estimate.
- Database matches are cached in the `nutrition_cache` table, keyed by the lower-cased food
  name and shared by all users.

Added in the uplift:

- `lookup_nutrition` rejects grams outside 1 to 2000 and `fallback_kcal_per_100g` outside
  0 to 900, and prices nothing in that case.
- `update_meal(meal_id, items)` re-prices an already-logged meal from the latest lookups, for
  re-estimates ([ADR 0007](0007-voice-first-sessions-optional-camera.md)).
- Lookups live only in the session that made them and expire after 30 minutes; after that,
  `log_meal` and `update_meal` refuse the food until it is looked up again.
- The output check flags a calorie number spoken more than 10 % outside every range the
  session's lookups and today's log support, or one spoken with no lookup at all, and the
  observer cues the model to correct it ([ADR 0010](0010-guardrails-in-code.md)).

## Consequences

- Every logged calorie number traces back to a FoodData Central entry or to a clearly labelled
  model estimate.
- Ranges carry the uncertainty to the user instead of hiding it.
- The ±15 % and ±30 % spreads are fixed rules of thumb, not calibrated error bars. The
  recognition eval ([ADR 0011](0011-evals.md)) measures how often the reference value falls in
  the spoken range.
- A model estimate still enters the log when the database has no match; it is marked, but it
  is the model's number.
- FoodData Central values are for a generic entry ("Rice, white, cooked, no added fat"), not
  the dish on the plate.

## Alternatives considered

| Option | Why not |
|---|---|
| Let the model state calories | Untraceable, varies between runs; this is the failure the rule exists to prevent. |
| Single number instead of a range | Overstates the precision of a portion estimated from video. |
| Model copies the lookup's numbers into `log_meal` | Tried first; a model can still mis-copy or invent them. Recomputing in code removes the chance. |
| Commercial nutrition API with restaurant dishes | Another paid key and terms; FoodData Central is free and public. Could be added behind the same `lookup` later. |

## Revisit when

The recognition eval shows the spoken range misses the reference value too often, which would
mean the spreads or the matching need work.
