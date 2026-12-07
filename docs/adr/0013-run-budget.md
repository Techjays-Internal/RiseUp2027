# 0013. A run budget for every session

- **Status:** Accepted
- **Date:** 2026-12-08
- **Implemented in:** Week 2 (`forkcast/budget.py`, `forkcast/tools.py`, `forkcast/observer.py`,
  `forkcast/live.py`, `forkcast/textmode.py`)

## Context

The Rise Up playbook's Week 2 asks for a per-run cap on steps and cost that stops cleanly. Forkcast
had none: a model that kept calling tools could loop until the live connection dropped, and a live
session left open kept streaming audio, and cost, for as long as the browser tab stayed open.

A live session's cost is mostly minutes, not tokens: on `gemini-4-live`'s published paid-tier
rates the microphone costs $0.005 a minute while it streams, Forkcast's voice $0.018 a minute,
and the camera $0.002 a minute ([forkcast/pricing.py](../../forkcast/pricing.py), checked
8 Dec 2026). ADK 2.16's live flow reports no per-turn token usage
([DECISIONS.md](../../DECISIONS.md)), so a budget has to estimate from what the bridge sees.

## Decision

`RunBudget` holds the caps; `BudgetMeter` counts against them. Defaults, set by the author on
8 Dec 2026, overridable by `FORKCAST_MAX_*` environment variables:

| Cap | Default | Enforced by |
|---|---|---|
| Tool calls per turn | 6 | `tools.guarded`: the call is refused with an error the model can act on |
| Tool calls per session | 40 | the same, and once a call is refused the session wraps up like the two caps below |
| Session length | 20 minutes | the live observer: one goodbye cue, then close code 4001 |
| Session cost | $0.25 estimated | the same; the text agent stops before its next model call |

- The live estimate is: minutes since the session started (the mic streams throughout) at the
  audio-in rate, plus the seconds of audio Forkcast sent at the audio-out rate, plus one second
  of video per camera frame. The text agent adds up each priced model call.
- Turns: the observer resets the per-turn count on each user utterance and each finished model
  turn; the text agent on each user message.
- Refusals: a refused call is not counted, so a model that retries doesn't use up the session
  faster. A refused write (`log_meal`, `log_water`, ...) tells the model that nothing was saved,
  so it doesn't confirm a meal that isn't in the log.
- Ending: when a cap passes, the observer sends `[app] ... say goodbye in one short sentence`.
  It ends the session on the first finished turn in which Forkcast spoke after the cue; a turn
  that was already running when the cue went out doesn't count. After 20 s it ends anyway.
  `BridgeControl.end(CLOSE_LIMIT)` makes `run_bridge` return 4001. The web app then lets the
  goodbye already queued in its player play out (at most 15 s) and ends the session with a note
  instead of reconnecting.
- The text agent also stops a turn after 8 model calls with a fixed reply, so a model that keeps
  calling refused tools still finishes.

## Consequences

- No session can loop or stay open without limit; every stop is a sentence, not a dropped socket.
- The live cost is an estimate from published rates, not a bill: it ignores the instruction's text
  tokens and any thinking. It errs low, which is why the cap is set well above a normal session
  (about 1.3¢ a minute).
- A user who wants a longer session presses Start talking again; nothing is lost, since every
  meal and memory is already saved.
- Counted in telemetry: each budget stop is a `budget_minutes` or `budget_cost` violation in the
  session summary.

## Alternatives considered

| Option | Why not |
|---|---|
| ADK's `RunConfig.max_llm_calls` | Raises an exception mid-turn instead of ending with a sentence, and does not apply to live minutes. |
| Close the WebSocket at the cap | The user hears Forkcast stop mid-sentence and the web app reconnects at once. |
| Count tokens from the live stream | ADK 2.16's live flow does not report them per turn. |

## Revisit when

Google's live API reports usage per turn (then price exact tokens), or real sessions show the
estimate far from the billed amount.
