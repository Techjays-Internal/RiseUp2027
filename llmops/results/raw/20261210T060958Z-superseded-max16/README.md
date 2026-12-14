# Superseded: answer limit too low (max_tokens 16)

The first full run. Gemini 3.8 Flash returned 336 empty answers out of 2,364: it sometimes
thinks even with `reasoning_effort: none`, the hidden thinking counts against the token
limit, and 16 tokens ran out before the one-word answer (`finish_reason: length`). Replayed
with 64 tokens, those rows answer normally. Token counts here also miss the hidden thinking
(Google's OpenAI-compatible endpoint leaves it out of `completion_tokens`).

Kept to show the mistake; the tables use the rerun with max_tokens 64 for every model
(DECISIONS.md D27).
