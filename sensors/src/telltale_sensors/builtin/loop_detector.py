"""Loop detector: an agent stuck repeating itself.

- ``loop.repeat`` (medium): the same tool with an identical argument hash at least
  ``repeat_threshold`` times *in a row* among the session's actions (tool, shell, file and
  network calls; model calls and tool results between them don't break the run). Value = run
  length. Tools listed in the manifest's ``polling_tools`` (or the config's) are exempt.
- ``loop.steps`` (medium): session steps exceed ``steps_factor ×`` the agent's median steps over
  prior sessions, with at least ``min_prior_sessions`` of them (same baseline rule as tokens).
  Fires once per session.
"""

from __future__ import annotations

from telltale_core.models import Evidence, Reading, SensorContext, Severity, SpanRecord
from telltale_core.patterns import redact
from telltale_sensors.base import BaseSensor
from telltale_sensors.config import LoopDetectorSettings
from telltale_sensors.session import SessionState
from telltale_sensors.spans import ACTION_EVENTS, agent_of, tool_of

STEPS_FLAG = "loop.steps"


class LoopDetector(BaseSensor):
    name = "loop_detector"
    version = "1.0.0"
    engine = "flow"
    kind = "flow"
    attaches_to = ACTION_EVENTS

    def read(self, ctx: SensorContext) -> list[Reading]:
        settings = self.settings
        assert isinstance(settings, LoopDetectorSettings)
        state = self.services.session_stats.get(ctx.span.session_id)
        readings: list[Reading] = []
        repeat = self._repeat(ctx, state, settings)
        if repeat is not None:
            readings.append(repeat)
        steps = self._steps(ctx, state, settings)
        if steps is not None:
            readings.append(steps)
        return readings

    def _key(self, span: SpanRecord, state: SessionState) -> tuple[str, str]:
        known = state.action_keys.get(span.span_id)
        if known is not None:
            return known
        # span not seen by this engine (e.g. window from storage): payload hash as args key
        return (tool_of(span) or str(span.event_type), span.payload_hash or span.span_id)

    def _repeat(
        self, ctx: SensorContext, state: SessionState, settings: LoopDetectorSettings
    ) -> Reading | None:
        tool, args_key = self._key(ctx.span, state)
        exempt = set(settings.polling_tools) | set(self.services.polling_tools)
        if tool in exempt:
            return None
        run = 1
        for span in reversed(ctx.recent_spans):
            if span.event_type not in ACTION_EVENTS:
                continue
            if self._key(span, state) != (tool, args_key):
                break
            run += 1
        if run < settings.repeat_threshold:
            return None
        args = ctx.payload.input_redacted if ctx.payload and ctx.payload.input_redacted else ""
        args = " ".join(args.split())
        args = args if len(args) <= 120 else args[:119] + "…"
        excerpt = redact(f"{tool} {args}".strip()).text
        return Reading(
            label="loop.repeat",
            value=float(run),
            severity=Severity(settings.severity),
            confidence=min(1.0, 0.7 + 0.1 * (run - settings.repeat_threshold)),
            evidence=Evidence(field="input", start=0, end=len(args), excerpt=excerpt),
        )

    def _steps(
        self, ctx: SensorContext, state: SessionState, settings: LoopDetectorSettings
    ) -> Reading | None:
        if STEPS_FLAG in state.flags:
            return None
        baseline = self.services.history.baseline(agent_of(ctx.span, ctx), "steps")
        if baseline is None or baseline.sessions < settings.min_prior_sessions:
            return None
        if baseline.median <= 0:
            return None
        ratio = state.step_count / baseline.median
        if ratio <= settings.steps_factor:
            return None
        state.flags.add(STEPS_FLAG)
        return Reading(
            label="loop.steps",
            value=round(ratio, 2),
            severity=Severity(settings.severity),
            confidence=min(1.0, 0.7 + 0.1 * (ratio - settings.steps_factor)),
            evidence=Evidence(
                field="session",
                start=0,
                end=0,
                excerpt=(
                    f"session steps={state.step_count} agent median={baseline.median:g} "
                    f"over {baseline.sessions} sessions"
                ),
            ),
        )
