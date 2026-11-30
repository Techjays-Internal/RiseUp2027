"""The Gupta ADK agent (live voice) + Runner + RunConfig builder.

Trimmed, single-agent copy of elevetr-agent's adk_service.build_run_config and
runner setup — the native-audio RunConfig is lifted almost verbatim (it's the
part that took real tuning). config.py has already bootstrapped Vertex auth by
the time this imports.
"""

from google.adk.agents import Agent
from google.adk.agents.run_config import RunConfig, StreamingMode
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types

from .config import settings
from .persona import build_instruction

# The live persona agent. Model is the latest Gemini Live native-audio model
# (env ROLEPLAY_LIVE_MODEL, default gemini-3.8-live).
gupta_agent = Agent(
    name="gupta_roleplay",
    model=settings.roleplay_live_model,
    instruction=build_instruction(),
)

_session_service = InMemorySessionService()
runner = Runner(app_name=settings.app_name, agent=gupta_agent, session_service=_session_service)


async def get_or_create_session(user_id: str, session_id: str):
    s = await _session_service.get_session(
        app_name=settings.app_name, user_id=user_id, session_id=session_id
    )
    if s is None:
        s = await _session_service.create_session(
            app_name=settings.app_name, user_id=user_id, session_id=session_id, state={}
        )
    return s


def build_run_config(voice_name: str | None = None) -> RunConfig:
    """Native-audio RunConfig for a Gemini Live model. Lifted from elevetr's
    adk_service.build_run_config (native-audio branch). gemini-3.8-live is
    audio-only and has affective dialog always on (it rejects the explicit
    flag), so we leave enable_affective_dialog unset."""
    model_id = settings.roleplay_live_model.lower()
    is_native_audio = "native-audio" in model_id or model_id.endswith("-live")
    accepts_affective_flag = "native-audio" in model_id  # only 2.5 native-audio
    voice = voice_name or settings.voice_name

    if not is_native_audio:
        # Half-cascade / text fallback (shouldn't happen with a -live model).
        return RunConfig(
            streaming_mode=StreamingMode.BIDI,
            response_modalities=["TEXT"],
            session_resumption=types.SessionResumptionConfig(),
        )

    return RunConfig(
        streaming_mode=StreamingMode.BIDI,
        response_modalities=["AUDIO"],
        speech_config=types.SpeechConfig(
            voice_config=types.VoiceConfig(
                prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=voice)
            )
        ),
        input_audio_transcription=types.AudioTranscriptionConfig(),
        output_audio_transcription=types.AudioTranscriptionConfig(),
        session_resumption=types.SessionResumptionConfig(),
        context_window_compression=types.ContextWindowCompressionConfig(
            sliding_window=types.SlidingWindow(target_tokens=8192),
            trigger_tokens=30000,
        ),
        save_live_audio=False,
        proactivity=None,
        enable_affective_dialog=(True if accepts_affective_flag else None),
        realtime_input_config=types.RealtimeInputConfig(
            automatic_activity_detection=types.AutomaticActivityDetection(
                end_of_speech_sensitivity=types.EndSensitivity.END_SENSITIVITY_LOW,
                silence_duration_ms=1000,
            ),
        ),
    )
