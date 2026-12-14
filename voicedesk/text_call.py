"""Drive a call over text through the same Pipecat pipeline the voice call uses.

The realtime model still answers in audio (that is how Live models work); we keep its
transcript and drop the audio. This is what the terminal call, the demo and the evals
use, so they test the real pipeline: same model, prompt, tools, guardrails and trace.
"""
from __future__ import annotations

import asyncio

from pipecat.audio.dtmf.types import KeypadEntry
from pipecat.frames.frames import EndFrame, InputDTMFFrame, LLMMessagesAppendFrame
from pipecat.pipeline.pipeline import Pipeline
from pipecat.pipeline.runner import PipelineRunner
from pipecat.pipeline.task import PipelineParams, PipelineTask

from .config import Settings
from .domain import Domain
from .harness import EVENT
from .pipeline import CallPipeline


class TextCall:
    def __init__(self, settings: Settings, domain: Domain, caller_number: str | None,
                 channel: str = "text", meta: dict | None = None):
        self.settings = settings
        self.call = CallPipeline(settings, domain, caller_number, channel, meta)
        self.task = PipelineTask(Pipeline(self.call.processors()),
                                 params=PipelineParams(enable_metrics=True, enable_usage_metrics=True),
                                 enable_rtvi=False)
        self._runner_task: asyncio.Task | None = None

    @property
    def harness(self):
        return self.call.harness

    @property
    def session(self):
        return self.call.session

    def last_reply(self) -> str:
        turns = [e for e in self.call.tracer.events if e["type"] == "model_turn"]
        return turns[-1]["text"] if turns else ""

    def _active_since(self, mark: int) -> bool:
        """Has the model started on this turn: output, a tool call, or a finished turn?"""
        rec = self.call.recorder
        return bool(rec.first_at or rec.tool_calls_in_turn or rec.turn_done.is_set()
                    or any(e["type"] in ("tool_call", "model_turn") for e in self.call.tracer.events[mark:]))

    async def _wait_turn(self, resend: list | None = None) -> str:
        """Wait for the model's reply. If the model shows no sign of life within the nudge time
        (a realtime session can drop a turn sent right after it says it is ready), send the
        same caller turn once more, and record that in the trace. Then wait out the full timeout."""
        before = len([e for e in self.call.tracer.events if e["type"] == "model_turn"])
        mark = len(self.call.tracer.events)
        nudge = min(self.settings.turn_nudge_s, self.settings.turn_timeout_s)
        timeout = self.settings.turn_timeout_s
        try:
            await asyncio.wait_for(self.call.recorder.turn_done.wait(), nudge if resend else timeout)
        except asyncio.TimeoutError:
            if resend and not self.session.ended and not self._active_since(mark):
                self.call.tracer.event("guard", reason="turn_resent",
                                       detail=f"no sign of a reply within {nudge}s; caller turn sent again")
                await self.task.queue_frame(LLMMessagesAppendFrame(messages=resend, run_llm=True))
            try:
                await asyncio.wait_for(self.call.recorder.turn_done.wait(), timeout - nudge if resend else 0.001)
            except asyncio.TimeoutError:
                if not self.session.ended:
                    self.call.tracer.event("guard", reason="turn_timeout",
                                           detail=f"no reply within {timeout}s")
        after = len([e for e in self.call.tracer.events if e["type"] == "model_turn"])
        return self.last_reply() if after > before else ""

    async def start(self) -> str:
        """Connect and get the greeting."""
        runner = PipelineRunner(handle_sigint=False)
        self._runner_task = asyncio.create_task(runner.run(self.task))
        await self.task.queue_frames(self.call.start_frames(with_audio=False))
        await self.call.wait_ready()
        return self.call.greeting

    async def say(self, text: str) -> str:
        text = text.replace(EVENT, "").strip()           # callers cannot fake system events
        events = await self.harness.on_caller_text(text, source="text")
        self.call.recorder.mark_asked()
        messages = [{"role": "user", "content": m} for m in [text, *events]]
        await self.task.queue_frame(LLMMessagesAppendFrame(messages=messages, run_llm=True))
        return await self._wait_turn(resend=messages)

    async def press(self, digits: str) -> str:
        self.call.recorder.mark_asked()
        frames = [InputDTMFFrame(button=KeypadEntry(d)) for d in digits if d in "0123456789*#"]
        if not (self.session.pending and digits in {"1", "2"}) and not digits.endswith("#"):
            frames.append(InputDTMFFrame(button=KeypadEntry.POUND))
        await self.task.queue_frames(frames)
        return await self._wait_turn()

    async def hang_up(self) -> str:
        """End the call. If the agent has not logged an outcome, the phone system asks it to."""
        reply = ""
        if not self.session.disposition and not self.session.ended:
            self.call.recorder.mark_asked()
            await self.task.queue_frame(LLMMessagesAppendFrame(messages=[{
                "role": "user",
                "content": f"{EVENT} The caller has hung up. Call log_call_outcome now. Do not speak to the caller."}],
                run_llm=True))
            for _ in range(int(self.settings.turn_timeout_s * 4)):
                if self.session.disposition:
                    break
                await asyncio.sleep(0.25)
        await self.task.queue_frame(EndFrame())
        if self._runner_task:
            try:
                await asyncio.wait_for(self._runner_task, 15)
            except asyncio.TimeoutError:
                await self.task.cancel()
        self.call.finish()
        return reply
