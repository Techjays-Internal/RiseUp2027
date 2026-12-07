# LangGraph spike: recorded output

Run on 2026-12-04 from the repository root, with no `GEMINI_API_KEY` in the environment, so
the model is the offline stand-in (a rule-based `BaseChatModel` written for the spike, not
Gemini).

```bash
uv run --with langgraph --with langchain-core python spikes/langgraph/spike.py
```

Versions uv resolved for that run: langgraph 1.2.25, langgraph-prebuilt 1.1.3,
langgraph-checkpoint 4.3.2, langchain-core 1.9.0, on CPython 3.12.12, with the project's own
dependencies (google-adk 2.16.0, httpx) from `uv.lock`. The millisecond figures are wall time
since the previous graph step and change from run to run; everything else is deterministic.

```text
Model: OfflineModel, a rule-based stand-in for the model written for this spike, not Gemini.
Tools: lookup_nutrition and log_meal from forkcast/tools.py; FoodData Central answered
from evals/data/fdc_fixtures.json; SQLite in a temporary directory.

== E1  user: "I had two boiled eggs and a slice of white toast for breakfast."
  step 1  agent     9.0 ms  tool_call lookup_nutrition {"items": [{"food": "egg, boiled", "grams": 100, "fallback_kcal_per_100g": 155}, {"food": "white bread, toasted", "grams": 30, "fallback_kcal_per_100g": 290}]}  (tokens n/a)
  step 2  tools     8.5 ms  tool_result lookup_nutrition: egg, boiled 100 g -> Egg, whole, boiled or poached (120-160 kcal); white bread, toasted 30 g -> Bread, white, toasted (70-100 kcal); plate 190-260 kcal, confidence high
  step 3  agent     1.2 ms  reply: "That's about 190 to 260 calories, want me to log it?"  (tokens n/a)
  meals in the log after E1: 0

== E2  user: "Yes, log it."
  step 1  agent     2.4 ms  tool_call log_meal {"items": [{"food": "egg, boiled", "grams": 100}, {"food": "white bread, toasted", "grams": 30}], "label": "breakfast", "source": "voice"}  (tokens n/a)
  step 2  tools     1.7 ms  tool_result log_meal: {"meal_id": 1, "duplicate": false, "kcal_low": 190, "kcal_high": 260, "confidence": "high"}
  step 3  agent     1.0 ms  reply: "Logged your breakfast: about 190 to 260 calories."  (tokens n/a)
  meals in the log after E2: 1

Logged: breakfast (meal_id 1): egg, boiled 100 g, white bread, toasted 30 g; 190-260 kcal, confidence high
The checkpointer's thread 'e1-e2' holds 8 messages from both turns.
```

How this lines up with the expected behaviour in
[the Week 1 rubric plan](../../docs/superpowers/plans/2026-12-04-week1-rubric.md):

| Example | Expected | Seen above |
|---|---|---|
| E1 | One `lookup_nutrition` call for the whole plate (egg, boiled ×2 ≈ 100 g; white bread, toasted ≈ 30 g); a range from that lookup; "want me to log it?"; nothing logged | One call with both foods; 190 to 260 kcal is the tool's `plate_kcal_low`/`plate_kcal_high`; 0 meals after E1 |
| E2 | `log_meal` with both foods and label `breakfast`, priced from the lookup; the reply confirms | `log_meal` with both foods, `breakfast`; the tool recomputed 190 to 260 kcal from the E1 lookup (`forkcast/tools.py`, `price()`); 1 meal after E2 |

"tokens n/a" is correct for the stand-in, which has no token usage. On the Gemini path the
same column prints `usage_metadata` from each `AIMessage`. The Gemini path was not run for
this record: there is no key in this environment. Its tool schemas were checked without a
key: `ChatGoogleGenerativeAI.bind_tools` turns both Forkcast tools into Gemini function
declarations, with the nested `FoodPortion` and `MealItem` objects inlined and the `label` and
`source` enums kept (see the README).
