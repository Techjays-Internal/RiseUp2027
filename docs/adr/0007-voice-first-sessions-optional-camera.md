# 0007. Voice-first sessions with an optional camera and re-estimates

- **Status:** Accepted
- **Date:** 2026-12-04
- **Implemented in:** the uplift (`forkcast/agent.py`, `forkcast/live.py`, `forkcast/server.py`,
  `forkcast/web/`)

## Context

In 0.1.0, Start asked for the camera and the microphone together, and the page said "Point the
camera at your plate." Forkcast was a plate scanner with a voice. The first session with a
real camera and mic in Chrome ran 4.5 minutes with about 25 spoken exchanges and logged one
snack. The model got no cue that a session had started: it spoke when it saw food or when
spoken to.

The author asked for a different shape (decision 6 in the uplift plan): Start opens a
voice-only session and Forkcast speaks first; a separate Camera button turns video on and off;
while the camera is on, Forkcast re-estimates when a later view shows its earlier estimate was
wrong.

Correcting a meal that is already logged needs a tool that 0.1.0 did not have.

## Decision

- **Start is voice-only.** The *Start talking* button asks for the microphone only and opens
  `/ws/live`; its first message is the `hello` with the user id, the access token and the
  `resume` flag ([ADR 0012](0012-server-issued-user-ids-and-no-secrets-in-urls.md)). When the
  live session starts the server sends `{"type":"ready","user":...,"name":...,"resumed":...}`.
- **Forkcast speaks first.** Before the model connection opens, the server queues a short text
  cue (`session_start_cue(profile, resumed, memories)` in `forkcast/agent.py`), so the model's
  first turn is a reply to it:
  - no name yet: a greeting that asks for their name;
  - a name but nothing learned yet (no memories, diet or allergies, `is_new_user`): a greeting
    by name and the first onboarding question, in one sentence
    ([ADR 0008](0008-per-user-memory-of-eating-habits.md));
  - anyone else: a greeting by name and a check-in, in one sentence;
  - `"resume": true` in the `hello` (the connection dropped and came back): carry on without
    greeting again.
- **Reconnect.** When a session that went live drops, the web app reconnects up to 3 times,
  after 1, 2 and 4 seconds, with `"resume": true`, and turns the camera back on in the new
  session if it was on. A refusal (close code 1008) is not retried.
- **Camera on demand.** The Camera button sends `{"type":"camera","on":true}` or `false`. The
  server answers each with `camera_cue(on)`: look at the food, or the camera is off and the
  chat continues by voice. Frames (`{"type":"image"}`, JPEG, at most one per second) are sent
  only while the camera is on.
- **Re-estimates.** While the camera is on, if a later view shows the earlier estimate was
  wrong (another portion, a food it missed), the model looks the plate up again and says the
  new range. If the meal is already logged it calls `update_meal(meal_id, items)`, which
  re-prices the meal from the latest lookups ([ADR 0003](0003-the-model-sees-the-database-counts.md)).
  If the plate has not changed, it stays quiet.
- **Lookup memory is per session.** `make_tools(store, nutrition, clock, user_id)` builds a
  fresh tool set per live session; remembered lookups expire after 30 minutes.
- **Short replies.** At most two short sentences per reply.
- **Voice-only logging.** A meal described in words is looked up and logged the same way, with
  `source="voice"`.

## Consequences

- Camera frames are sent only when the user asks for them, which saves tokens and is less
  intrusive.
- The greeting and the camera cues are text sent to the model, so their wording varies from
  session to session, and the model can ignore them. Whether it follows them is checked in
  live runs, not guaranteed by code.
- Re-estimating can make Forkcast talk more. The "stay quiet if the plate has not changed"
  rule and the two-sentence limit are what keep it in check, and both depend on the model.
- A reconnect with `"resume": true` does not replay the conversation; the model is only told
  not to greet again.

## Alternatives considered

| Option | Why not |
|---|---|
| Camera and mic always on (0.1.0) | Sends a frame every second whether or not there is food, and makes every session a plate scan. |
| Push-to-talk | Loses the natural back-and-forth that Gemini Live's voice activity detection gives. |
| Separate photo upload and label reader (blueprint section 5) | Still planned in the blueprint; it does not replace a live conversation and is not part of this uplift. |
| Re-estimate by logging a second meal | Doubles the day's total; `update_meal` corrects the one meal instead. |

## Revisit when

Live runs or the policy eval show the model ignoring the start or camera cues, or
re-estimates becoming chatty.
