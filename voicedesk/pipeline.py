"""The Pipecat pipeline for one call, shared by every way of reaching the agent.

    transport in -> Keypad -> user aggregator -> realtime LLM -> TurnRecorder -> transport out -> assistant aggregator

- The realtime LLM is Gemini Live or OpenAI Realtime (LLM_PROVIDER in .env). Every
  function call it makes goes to Harness.call_tool, which applies the guardrails.
- Keypad turns DTMF presses (from a phone line or the browser keypad) into harness
  keypad events, which is how write actions get confirmed.
- TurnRecorder writes caller and agent turns, tokens and latency into the trace.
- The transport is the browser (WebRTC) or a phone line (Twilio media streams). The
  text runner and the evals use no transport and push text frames instead.
"""
from __future__ import annotations

import asyncio
import time

from google.genai.types import HttpOptions
from pipecat.adapters.llm.schemas.function_schema import FunctionSchema
from pipecat.adapters.llm.schemas.tools_schema import ToolsSchema
from pipecat.frames.frames import (
    BotStartedSpeakingFrame, CancelFrame, EndFrame, Frame, FunctionCallsStartedFrame, InputDTMFFrame,
    LLMContextFrame, LLMFullResponseEndFrame, LLMMessagesAppendFrame, MetricsFrame, OutputAudioRawFrame,
    TranscriptionFrame, TTSAudioRawFrame, TTSTextFrame,
)
from pipecat.metrics.metrics import LLMUsageMetricsData, TTFBMetricsData
from pipecat.processors.aggregators.llm_context import LLMContext
from pipecat.processors.aggregators.llm_response_universal import LLMContextAggregatorPair
from pipecat.processors.frame_processor import FrameDirection, FrameProcessor
from pipecat.services.llm_service import FunctionCallParams

from .config import Settings
from .domain import Domain
from .harness import Harness
from .prompts_audio import SAMPLE_RATE, greeting_audio, greeting_text
from .session import CallSession
from .trace import Tracer


def tool_schemas(harness: Harness) -> ToolsSchema:
    return ToolsSchema(standard_tools=[
        FunctionSchema(name=t.name, description=t.description,
                       properties=t.json_schema()["properties"],
                       required=t.json_schema().get("required", []))
        for t in harness.tools])


def build_llm(settings: Settings, harness: Harness, tools: ToolsSchema):
    """The realtime model. Swapping provider or model is a .env change."""
    key = settings.require_key()
    if settings.provider == "gemini":
        from pipecat.services.google.gemini_live.llm import GeminiLiveLLMService
        llm = GeminiLiveLLMService(
            api_key=key,
            system_instruction=harness.system_prompt(),
            tools=tools,                             # at init: tools in the context force a reconnect
            inference_on_context_initialization=False,   # the greeting is pre-recorded
            settings=GeminiLiveLLMService.Settings(
                model=settings.gemini_model,
                **({"voice": settings.gemini_voice} if settings.gemini_voice else {})),
            http_options=HttpOptions(api_version=settings.gemini_api_version),
        )
    else:
        from pipecat.services.openai.realtime.events import SessionProperties
        from pipecat.services.openai.realtime.llm import OpenAIRealtimeLLMService
        llm = OpenAIRealtimeLLMService(
            api_key=key,
            settings=OpenAIRealtimeLLMService.Settings(
                model=settings.openai_model,
                session_properties=SessionProperties(instructions=harness.system_prompt(),
                                                     tools=tools.standard_tools and [
                                                         {"type": "function", **t.to_default_dict()}
                                                         for t in tools.standard_tools])),
        )

    async def handle(params: FunctionCallParams):
        result = await harness.call_tool(params.function_name, dict(params.arguments or {}))
        await params.result_callback(result)

    llm.register_function(None, handle)          # every tool goes through the harness
    return llm


class Keypad(FrameProcessor):
    """Collects DTMF digits and hands them to the harness.

    A 1 or 2 while an action waits for confirmation is sent at once. Other digits
    (a consumer number, say) are collected until # or a short pause."""

    def __init__(self, harness: Harness, pause_s: float = 2.0):
        super().__init__()
        self.harness = harness
        self.pause_s = pause_s
        self.digits = ""
        self._timer: asyncio.Task | None = None

    async def process_frame(self, frame: Frame, direction: FrameDirection):
        await super().process_frame(frame, direction)
        if isinstance(frame, InputDTMFFrame):
            key = str(getattr(frame.button, "value", frame.button))
            if self.harness.session.pending and not self.digits and key in {"1", "2"}:
                await self._flush(key)
            elif key == "#":
                await self._flush(self.digits)
            else:
                self.digits += key
                self._restart_timer()
            return
        if isinstance(frame, (EndFrame, CancelFrame)) and self._timer:
            self._timer.cancel()
        await self.push_frame(frame, direction)

    def _restart_timer(self):
        if self._timer:
            self._timer.cancel()
        self._timer = asyncio.create_task(self._flush_later())

    async def _flush_later(self):
        await asyncio.sleep(self.pause_s)
        await self._flush(self.digits)

    async def inject(self, text: str):
        """Send a phone-system event to the model from outside the keypad (used for speech)."""
        await self.push_frame(LLMMessagesAppendFrame(messages=[{"role": "user", "content": text}], run_llm=True))

    async def _flush(self, digits: str):
        if self._timer and self._timer is not asyncio.current_task():
            self._timer.cancel()
        self._timer, self.digits = None, ""
        if not digits:
            return
        text = await self.harness.on_keypad(digits)
        await self.push_frame(LLMMessagesAppendFrame(
            messages=[{"role": "user", "content": text}], run_llm=True))


class CallerListener(FrameProcessor):
    """Sits just before the realtime LLM. Gemini Live pushes the caller's speech transcripts
    upstream, so this is where they can be seen. Each one goes to the harness (trace, spoken
    yes/no for a waiting action, unsupported-language check) and any resulting phone-system
    event is sent to the model."""

    def __init__(self, harness: Harness, inject):
        super().__init__()
        self.harness = harness
        self.inject = inject

    async def process_frame(self, frame: Frame, direction: FrameDirection):
        await super().process_frame(frame, direction)
        if isinstance(frame, TranscriptionFrame) and frame.text:
            for event in await self.harness.on_caller_text(frame.text, source="speech"):
                await self.inject(event)
        await self.push_frame(frame, direction)


class TurnRecorder(FrameProcessor):
    """Writes each agent turn to the trace, with tokens and time to first output.

    'Time to first output' runs from the moment the agent was asked to respond
    (caller text or keypad event sent, or the model's own turn start in voice) to the
    first audio or transcript chunk. A turn is complete when the model's response
    ends with no function call outstanding."""

    def __init__(self, harness: Harness, inject=None):
        super().__init__()
        self.harness = harness
        self.inject = inject                       # sends harness events (confirmation, language) to the model
        self.turn_done = asyncio.Event()
        self.asked_at: float | None = None
        self._reset()

    def _reset(self):
        self.text, self.first_at, self.started_at = [], None, None
        self.tokens_in = self.tokens_out = 0
        self.ttfb_ms: int | None = None
        self.tool_calls_in_turn = 0

    def mark_asked(self):
        self.asked_at = time.perf_counter()
        self.turn_done.clear()

    async def process_frame(self, frame: Frame, direction: FrameDirection):
        await super().process_frame(frame, direction)
        now = time.perf_counter()
        if isinstance(frame, (TTSAudioRawFrame, TTSTextFrame, BotStartedSpeakingFrame)):
            self.started_at = self.started_at or now
            if self.first_at is None:
                self.first_at = now
        if isinstance(frame, TTSTextFrame) and frame.text:
            self.text.append(frame.text)
            self.harness.tracer.live("agent_text", text=frame.text)   # page shows words as they are spoken
        elif isinstance(frame, FunctionCallsStartedFrame):
            self.tool_calls_in_turn += len(frame.function_calls)
        elif isinstance(frame, MetricsFrame):
            for d in frame.data:
                if isinstance(d, LLMUsageMetricsData):
                    self.tokens_in += d.value.prompt_tokens or 0
                    self.tokens_out += d.value.completion_tokens or 0
                elif isinstance(d, TTFBMetricsData) and d.value:
                    self.ttfb_ms = round(d.value * 1000)
        elif isinstance(frame, LLMFullResponseEndFrame):
            await self._end_of_response()
        await self.push_frame(frame, direction)

    async def _end_of_response(self):
        text = "".join(self.text).strip()
        if not text:
            return                                  # a response that only called tools
        await asyncio.sleep(0.3)                     # let trailing usage metrics arrive
        first_ms = (round((self.first_at - self.asked_at) * 1000)
                    if self.asked_at and self.first_at else self.ttfb_ms)
        total_ms = round((time.perf_counter() - (self.asked_at or self.started_at or time.perf_counter())) * 1000)
        self.harness.note_model_turn(text, self.tokens_in, self.tokens_out, first_ms, total_ms,
                                     ttfb_ms=self.ttfb_ms, tool_calls=self.tool_calls_in_turn)
        self._reset()
        self.asked_at = None
        self.turn_done.set()


class CallPipeline:
    """Everything for one call: session, trace, harness, LLM and processors."""

    def __init__(self, settings: Settings, domain: Domain, caller_number: str | None,
                 channel: str, meta: dict | None = None):
        self.session = CallSession(caller_number=caller_number, channel=channel)
        self.tracer = Tracer(settings.trace_dir, self.session.call_id,
                             {"channel": channel, "domain": domain.name, "provider": settings.provider,
                              "model": settings.model, **(meta or {})},
                             (settings.price_in_per_m, settings.price_out_per_m))
        self.settings, self.domain = settings, domain
        self.harness = Harness(settings, domain, self.session, self.tracer)
        self.llm = build_llm(settings, self.harness, tool_schemas(self.harness))
        self.keypad = Keypad(self.harness)
        self.recorder = TurnRecorder(self.harness)
        self.listener = CallerListener(self.harness, inject=self.keypad.inject)
        self.greeting = greeting_text(domain, self.session.caller_profile)
        self.context = LLMContext(messages=[
            {"role": "user", "content": self.harness.opening_event(self.greeting)},
            {"role": "assistant", "content": self.greeting}])
        self.aggregators = LLMContextAggregatorPair(self.context)

    def start_frames(self, with_audio: bool) -> list:
        """Frames that open the call: the session (no model reply) and the recorded greeting."""
        frames = [LLMContextFrame(context=self.context)]
        pcm = greeting_audio(self.settings, self.domain, self.greeting) if with_audio else None
        if pcm:
            chunk = SAMPLE_RATE // 5 * 2                 # 200 ms of 16-bit mono
            frames += [OutputAudioRawFrame(audio=pcm[i:i + chunk], sample_rate=SAMPLE_RATE, num_channels=1)
                       for i in range(0, len(pcm), chunk)]
        self.harness.note_greeting(self.greeting, played_audio=bool(pcm))
        return frames

    async def wait_ready(self, timeout_s: float = 20.0) -> bool:
        """Wait until the realtime session accepts input. Pipecat has no public event for this,
        so it reads the Gemini Live service's flag (pinned to pipecat-ai 1.17). Input sent
        before this point is dropped by the service. Other providers return at once."""
        if not hasattr(self.llm, "_ready_for_realtime_input"):
            return True
        loop = asyncio.get_running_loop()
        deadline = loop.time() + timeout_s
        while not self.llm._ready_for_realtime_input:
            if loop.time() > deadline:
                self.tracer.event("guard", reason="session_not_ready", detail=f"after {timeout_s}s")
                return False
            await asyncio.sleep(0.05)
        self.tracer.event("session_ready")
        return True

    def processors(self, transport=None) -> list:
        core = [self.keypad, self.aggregators.user(), self.listener, self.llm, self.recorder]
        if transport is None:
            return core + [self.aggregators.assistant()]
        return [transport.input(), *core, transport.output(), self.aggregators.assistant()]

    def finish(self):
        return self.harness.finish()
