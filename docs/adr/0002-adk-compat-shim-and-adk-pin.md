# 0002. Run gemini-4-live on ADK's newer live protocol with a shim, and pin ADK 2.16.0

- **Status:** Accepted
- **Date:** 2026-12-04
- **Implemented in:** 0.1.0 (`forkcast/adk_compat.py`, commit `c2b6d74`)

## Context

ADK 2.16 chooses the live wire protocol per connection from the model name.
`google.adk.utils.model_name_utils._is_gemini_3_x_live()` only recognises `gemini-3.*-live`
names, and `GeminiLlmConnection` stores the result in `self._is_gemini_3_x_live`. For
`gemini-4-live` the flag was `False`, so ADK used its pre-3.x protocol:

- **Frames and audio went in the deprecated `media` field** of `send_realtime_input`. The model
  never saw the camera. In a live probe a frame of eggs and toast was described as chicken and
  broccoli.
- **Tool calls were held until the turn ended.** On the newer protocol the model does not end
  its turn until it has the tool result, so BLOCKING tools deadlocked: the model waited for the
  result, ADK waited for the end of the turn. We had to fall back to non-blocking tools, which
  let the model talk before the lookup returned (see [ADR 0004](0004-blocking-tools-and-one-plate-lookup.md)).

ADK uses the same name check in one more place: `flows/llm_flows/basic.py` strips
`proactivity` (and `enable_affective_dialog`) from the connect config for models it reports as
`gemini-3.x` live. Making that check return `True` for gemini-4 would silently switch proactive
video off, which is the reason Forkcast uses this model.

## Decision

`forkcast/adk_compat.py` wraps `GeminiLlmConnection.__init__`. After the original constructor
runs, it sets the per-connection flag `_is_gemini_3_x_live = True` when the model name:

- starts with `gemini-4`,
- contains `-live`,
- and does not contain `translate`.

It does **not** patch `model_name_utils._is_gemini_3_x_live`, so `proactivity` is still sent.
The patch is idempotent (guarded by `GeminiLlmConnection._forkcast_patched`) and is applied by
importing `forkcast.agent`, so any import of the server applies it.

`google-adk` is pinned to exactly `2.16.0` in `pyproject.toml`, because the shim depends on a
private attribute.

`tests/test_adk_compat.py` pins the behaviour:

- frames go out as `video` and audio as `audio` for `gemini-4-live`;
- versioned names (`gemini-4-live-preview-12-2025`) are covered;
- other models (`gemini-2.5-flash-native-audio`, `gemini-4-live-translate`) are unchanged;
- importing `forkcast.server` applies the patch;
- the shared name check still returns `False` for `gemini-4-live`, so proactivity is kept.

## Consequences

- The model sees camera frames, and tool calls are yielded as soon as they arrive, which made
  BLOCKING tools work ([ADR 0004](0004-blocking-tools-and-one-plate-lookup.md)).
- The shim reaches into ADK internals. Any ADK upgrade must re-run `tests/test_adk_compat.py`
  and a live session with the camera; the pin makes that a deliberate step.
- ADK 2.16 also exposes `send_context_update()` only for connections with this flag set, so the
  shim makes it available for gemini-4 too. Forkcast does not use it yet (see
  [ADR 0008](0008-per-user-memory-of-eating-habits.md)).

## Alternatives considered

| Option | Why not |
|---|---|
| Patch `model_name_utils._is_gemini_3_x_live` | Also used to strip `proactivity`; proactive video would be turned off. |
| Fork ADK or vendor a patched copy | More code to carry than one flag. |
| Drop ADK and use `google-genai` live directly | Possible fallback, but we would rewrite the tool loop and session handling the shim lets us keep. |
| Use a `gemini-3.x` live model | Works on ADK as shipped, but loses Gemini 4's proactive video, the point of the demo. |
| Wait for an ADK release | The model was days old; no release date was known. |

## Revisit when

An ADK release recognises gemini-4 live models. Then delete `forkcast/adk_compat.py` and its
import in `forkcast/agent.py`, unpin `google-adk`, and keep the frame-field tests as a
regression check against the new version.
