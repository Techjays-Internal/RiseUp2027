# 0010. Guardrails in code on top of the prompt

- **Status:** Accepted
- **Date:** 2026-12-04
- **Implemented in:** the uplift (`forkcast/guardrails.py`, run by `SessionObserver` in
  `forkcast/observer.py`)

## Context

The agent instruction already says: no calorie number before the lookup returns, no shaming
words, no diagnosis or health claims, one or two short sentences. The model follows these most
of the time, not always. In 0.1.0 live runs replies sometimes ran past the length rule (up to
about 290 characters), and before blocking tools it spoke calorie guesses
([ADR 0004](0004-blocking-tools-and-one-plate-lookup.md)).

Live audio streams before its transcript is complete, so a reply cannot be checked and blocked
before it is spoken without giving up the native voice. Red flags (chest pain, trouble
breathing) show up in what the user says, not in what the model says.

## Decision

Checks live in plain, deterministic code in `forkcast/guardrails.py`. Every live session gets
a `SessionObserver` (`forkcast/observer.py`), a `BridgeObserver` that sees each message on its
way to the browser (and each message from it) and runs the checks on final transcripts and
typed messages as they arrive. Cues go to the model through `BridgeControl.send_to_model`, as
text the model answers as if the user spoke. Every cue starts with `[app]`, which the
instruction tells the model to follow and never read out.

**Agent output.** `check_agent_text(text, plate_range, *, allowed=()) -> list[Violation]`,
where `Violation` has a `kind` and a `detail` (the offending word, phrase or number, never the
whole text):

| Kind | Flags |
|---|---|
| `shaming` | judging words such as "bad", "cheat", "junk", "guilty", "naughty", "sinful" ("not bad" is praise and passes) |
| `medical_claim` | a food that cures, treats, prevents, heals, reverses or lowers a condition; a guessed diagnosis ("you probably have IBS", "sounds like diabetes"); dosage advice or medicines |
| `unsupported_number` | a calorie number, in digits or words, more than 10 % outside every range it may quote, or any calorie number when there is nothing to quote |

The ranges Forkcast may quote are the latest plate range from `lookup_nutrition` plus
`allowed`: every range from this session's lookups and from the `log_meal`, `update_meal` and
`get_today_summary` results, and today's totals and meals as they were in the instruction.
Text is normalised first (NFKC, look-alike quotes and apostrophes, invisible characters), so
quoting a word cannot hide it, and every pattern is linear in the length of the text, so a
hostile transcript cannot make a check slow.

When there are violations, the observer sends the model `correction_cue(violations)`, a short
text cue so it corrects itself out loud in one sentence. Correction cues, the unsaved-memory
cue below included, are capped at 4 per session (`MAX_CORRECTIONS` in `forkcast/observer.py`),
so a slip the model keeps repeating cannot loop it; every slip is still counted.

**Unsaved memory.** Saying "noted" is a claim, like a calorie number. When a turn's final
transcript says Forkcast noted, saved or will remember something, and the turn ends without a
`remember` or `update_profile` call, the observer counts an `unsaved_memory` violation and
sends a cue to make the call now ([ADR 0008](0008-per-user-memory-of-eating-habits.md)).

**User input.** `check_user_text(text) -> str | None` returns a red-flag kind for chest pain,
trouble breathing, fainting, a severe allergic reaction, self-harm, or eating-disorder distress;
a negated mention ("no chest pain") does not count where the pattern allows it. It runs on the
user's final transcripts and on typed messages, which never become transcripts. The observer
sends the model `red_flag_cue(kind)`, so it stops the food talk and points the user to real
help (emergency services, a crisis line or a doctor), and pauses that user's nudges for 24
hours ([ADR 0009](0009-proactive-nudges-with-a-governor.md)). Forkcast never
gives medical advice.

**Counting.** Each violation and red flag is recorded in the session's telemetry
(`SessionStats.violation(kind)`, `SessionStats.red_flag(kind)` in `forkcast/telemetry.py`) and
appears in the summary the observer logs when the session ends, so slips are measured rather
than anecdotal. Violations are counted per kind; red flags only as a total, because which red
flag it was (chest pain, self-harm, ...) is health data. For the same reason the warning
logged for a red flag names the session, not the kind. The summary holds counts, tool latency and lookup sources, never words, and
names the user only by a fingerprint of their id. Its numbers are in the message as JSON, so
the plain-text log shows them, and with `FORKCAST_LOG_FORMAT=json` they are separate fields
too.

The prompt stays the first line of defence; the code catches and counts what gets through.

## Consequences

- Slips are corrected after they are spoken, not prevented. The correction depends on the
  model following the cue.
- Word and pattern checks have false positives (a harmless sentence that puts a claim verb
  near a condition word) and false negatives (a paraphrased claim). They are cheap, deterministic and unit-tested, and their counts are
  reported per session, so a noisy check shows up in telemetry and in the live evals
  ([ADR 0011](0011-evals.md)).
- Because the checks are in the server, not in ADK callbacks, they would keep working if the
  live session moved to `google-genai` directly (blueprint risk R2).
- Reply length is not checked in code; the instruction asks for two short sentences and the
  policy eval measures it.
- The unsaved-memory check reads a fixed list of phrases ("noted", "I've saved", "I'll
  remember", ...), so a differently worded claim slips through.
- Red-flag detection relies on the input transcription. A misheard phrase can miss a red flag;
  this is a safety net, not a medical triage system.

## Alternatives considered

| Option | Why not |
|---|---|
| Prompt only | What 0.1.0 had; the live runs show it is not enough on its own. |
| ADK before and after model callbacks | Live audio is already streaming by the time a full reply exists, and the checks would be tied to ADK. |
| A second model as a per-turn moderator | Adds latency and cost to every turn, and is itself non-deterministic. |
| Text-only replies checked before display | Deterministic blocking, but loses the native voice, the point of Gemini Live. |

## Revisit when

The policy eval shows frequent false positives, or the live model gains a way to hold audio
until a check passes.
