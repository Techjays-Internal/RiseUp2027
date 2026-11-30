# 0005. FoodData Central matching rule

- **Status:** Accepted
- **Date:** 2026-12-04
- **Implemented in:** 0.1.0 (commit `2c88599`)

## Context

FoodData Central's search ranks results by text relevance, not by "is this the same food".
The first client took the first result with an energy value. Real searches on 2026-12-04
showed what that does:

| Query | First result | What was meant |
|---|---|---|
| white rice | "Beans and white rice" (164 kcal/100 g) | plain cooked white rice was result 11 of the list |
| banana | "Bananas, dehydrated, or banana powder" (346 kcal/100 g) | "Banana, raw" (97 kcal/100 g) |
| stuffed eggplant | "Eggplant dip" | no entry for the dish |

The page size was 5, so the right entry for white rice was not even in the response. Plain
"toast" has the same problem in another form: "Melba toast" is a different food, and the
entry that fits is "Bread, white, toasted", whose first word is not in the query. Also,
`GET` searches with the `dataType` list in the query string got HTTP 400 from the real API.

## Decision

`NutritionClient._search` and `_pick` in `forkcast/nutrition.py`:

1. **Request:** `POST https://api.nal.usda.gov/fdc/v1/foods/search` with a JSON body
   (`query`, `pageSize: 25`, `dataType: ["Survey (FNDDS)", "SR Legacy", "Foundation"]`). The
   key goes in the `X-Api-Key` header, never the URL.
2. **Words:** query and result descriptions are lower-cased and split into words; stopwords
   (`and`, `with`, `or`, `of`, `the`, `a`, `in`, `on`, `as`, `to`) are dropped. Two words are
   the same if they share a simple form (`-s`, `-es`, `-d`, `-ed`, and `-ies`/`-ied` to `-y`),
   so "toasted" matches "toast" and "eggs" matches "egg", but "egg" does not match "eggplant".
3. **Same main food:** the result's first word must be one of the query's words.
4. **Nothing missing:** the result must contain every query word.
5. **Fewest extra words wins:** count the result's words that are neither query words nor
   neutral (`cooked`, `raw`, `ns`, `nfs`, `type`, `fat`, `no`, `added`, `whole`, `plain`,
   `regular`); the lowest count wins, ties go to FoodData Central's order.
6. Only results with an energy value in kcal (nutrient `208`) count.
7. **No acceptable result means no match:** the lookup falls back to the model's estimate
   with the wider range ([ADR 0003](0003-the-model-sees-the-database-counts.md)).
8. Every match or miss is logged at DEBUG level with the query and the matched name; food
   names are health data, so they stay out of the log at the default INFO level. A failed
   request is logged as a warning with the HTTP status or exception class only, never the key
   or the food.

What the rule picks, from `tests/test_nutrition.py` (real result orders):

| Query | Picked |
|---|---|
| white rice | "Rice, white, cooked, no added fat" |
| banana | "Banana, raw" |
| stuffed eggplant | no match, model estimate |
| toast | no match, model estimate |
| white bread toasted | "Bread, white, toasted" |
| boiled eggs | "Egg, whole, boiled or poached" (not eggplant) |
| fried fish | "Fish, NS as to type, fried" (generic beats "bass" or "catfish") |

In the uplift the agent instruction also asks the model to name foods the way the database
does ("white rice, cooked", "white bread, toasted"), and the offline `matching` eval suite
runs a golden set of recorded searches through this rule in CI ([ADR 0011](0011-evals.md)).

## Consequences

- Precision over recall: a wrong match produces a confident wrong number, a miss produces a
  labelled estimate. We prefer the miss.
- Regional dishes and loosely named foods fall back to estimates more often.
- The rule is deterministic and runs offline, so every real failure becomes a test case.
- It is English-only and has no synonyms ("curd" and "yogurt" are different words to it).

## Alternatives considered

| Option | Why not |
|---|---|
| First result with an energy value | The bug this record fixes. |
| The API's require-all-words option alone | "Beans and white rice" still contains every query word. |
| Embedding similarity between query and descriptions | Another model call per food, adds latency, and is harder to test deterministically. |
| Let the model choose among the results | An extra round trip in a live conversation, and it puts the model back in charge of numbers. |

## Revisit when

The `matching` eval or live logs show many misses for common foods, or a synonym list becomes
cheaper than teaching the model the database's names.
