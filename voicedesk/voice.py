"""Run one voice call over a Pipecat transport (browser WebRTC or a phone line)."""
from __future__ import annotations

import asyncio

from pipecat.audio.dtmf.types import KeypadEntry
from pipecat.frames.frames import EndFrame, InputDTMFFrame, OutputTransportMessageUrgentFrame
from pipecat.pipeline.pipeline import Pipeline
from pipecat.pipeline.runner import PipelineRunner
from pipecat.pipeline.task import PipelineParams, PipelineTask

from .config import Settings
from .domain import Domain
from .pipeline import CallPipeline


async def run_voice_call(settings: Settings, domain: Domain, transport, caller_number: str | None,
                         channel: str, send_trace_to_client: bool = False) -> None:
    call = CallPipeline(settings, domain, caller_number, channel)
    task = PipelineTask(Pipeline(call.processors(transport)),
                        params=PipelineParams(enable_metrics=True, enable_usage_metrics=True),
                        enable_rtvi=False, idle_timeout_secs=settings.max_call_seconds)

    if send_trace_to_client:
        # The browser shows the live trace next to the call (transcripts, tools, guards).
        def forward(event: dict):
            asyncio.get_running_loop().create_task(task.queue_frame(
                OutputTransportMessageUrgentFrame(message={"type": "trace", "event": event})))
        call.tracer.listeners.append(forward)

    @transport.event_handler("on_client_connected")
    async def on_connected(_transport, _client):
        await task.queue_frames(call.start_frames(with_audio=True))   # recorded greeting plays at once

    @transport.event_handler("on_client_disconnected")
    async def on_disconnected(_transport, _client):
        await task.cancel()

    @transport.event_handler("on_app_message")
    async def on_app_message(_transport, message, *_):
        # Browser keypad: {"type": "keypad", "digit": "1"}. Phone lines send DTMF frames directly.
        if isinstance(message, dict) and message.get("type") == "keypad":
            digit = str(message.get("digit", ""))
            if digit in {e.value for e in KeypadEntry}:
                await task.queue_frame(InputDTMFFrame(button=KeypadEntry(digit)))

    async def hang_up_when_done():
        # end_call or a transfer ends the call after the agent's last words are spoken.
        while not task.has_finished():
            await asyncio.sleep(0.5)
            s = call.session
            if (s.ended or s.transferred) and call.recorder.turn_done.is_set():
                await asyncio.sleep(1.5)
                await task.queue_frame(EndFrame())
                return

    watcher = asyncio.create_task(hang_up_when_done())
    try:
        await PipelineRunner(handle_sigint=False).run(task)
    finally:
        watcher.cancel()
        call.finish()
