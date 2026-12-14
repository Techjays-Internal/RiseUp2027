"""Token counter: per-span token readings, per-session spike against the agent's baseline.

- Every LLM span with token data gets an info ``tokens`` reading: value = input + output +
  cache read + cache write; the breakdown is in the evidence excerpt.
- ``token_spike`` (medium) fires once per session when the session's running total exceeds
  ``spike_factor ×`` the agent's median over prior sessions, and only when the agent has at
  least ``min_prior_sessions`` prior sessions (baseline from the ``HistoryProvider``).
- ``rollup_tokens`` gives per-endpoint and per-model totals from spans (for M09).
- D-16/D-18: an LLM span with no usage but with captured text gets a separate info
  ``tokens.estimated`` reading counted by ``estimator`` (default: the vendored local Claude
  legacy tokenizer; ``words`` = words x ``estimate_factor``; ``anthropic_api`` opt-in, see
  ``telltale_sensors.tokenize``); the evidence names the method. It is a lower bound (captured
  text omits system prompt, history and tool definitions), never priced and never added to
  the exact ``tokens`` readings or the exact session total. A spike that only crosses the
  threshold once estimates are counted says so in its evidence.
"""

from __future__ import annotations

import math
import threading
from collections.abc import Iterable
from dataclasses import dataclass

from telltale_core.models import Evidence, Reading, SensorContext, Severity, SpanRecord
from telltale_core.schema import EventType
from telltale_sensors.base import BaseSensor
from telltale_sensors.config import TokenCounterSettings
from telltale_sensors.spans import agent_of, token_counts
from telltale_sensors.tokenize import (
    TOKENIZER_NAME,
    ApiCounter,
    payload_text,
    tokenizer_count,
    word_count,
)

SPIKE_FLAG = "token_spike"
ESTIMATED_LABEL = "tokens.estimated"


def captured_words(text: str | None) -> int:
    """Whitespace-separated words in captured text (JSON payloads: string values only)."""
    return word_count(text)


def estimate_tokens(words: int, factor: float) -> int:
    return math.ceil(words * factor) if words > 0 else 0


class TokenCounter(BaseSensor):
    name = "token_counter"
    version = "1.0.0"
    engine = "rule"
    kind = "point"
    attaches_to = frozenset({EventType.LLM_CALL})

    def read(self, ctx: SensorContext) -> list[Reading]:
        counts = token_counts(ctx.span)
        settings = self.settings
        assert isinstance(settings, TokenCounterSettings)
        if counts is None:
            return self._estimate(ctx, settings)
        total = sum(counts.values())
        breakdown = " ".join(f"{k}={v}" for k, v in counts.items())
        readings = [
            Reading(
                label="tokens",
                value=float(total),
                severity=Severity.INFO,
                confidence=1.0,
                evidence=Evidence(field="usage", start=0, end=0, excerpt=breakdown),
            )
        ]
        spike = self._spike(ctx, settings)
        if spike is not None:
            readings.append(spike)
        return readings

    def _api(self, settings: TokenCounterSettings) -> ApiCounter | None:
        if settings.estimator != "anthropic_api":
            return None
        with self._api_lock:
            if getattr(self, "_api_counter", None) is None:
                self._api_counter = ApiCounter(
                    url=settings.anthropic_url,
                    model=settings.anthropic_model,
                    api_key_env=settings.anthropic_api_key_env,
                    timeout_s=settings.anthropic_timeout_s,
                )
            return self._api_counter

    _api_lock = threading.Lock()
    _api_counter: ApiCounter | None = None

    def count(self, text: str, settings: TokenCounterSettings) -> tuple[int, str]:
        """(estimated tokens, method) for ``text`` per ``settings.estimator``; fail-open."""
        if settings.estimator in ("tokenizer", "anthropic_api"):
            n = tokenizer_count(text)
            if n is not None:
                return n, f"tokenizer {TOKENIZER_NAME}"
        words = len(text.split())
        method = f"words x {settings.estimate_factor:g}"
        if settings.estimator != "words":
            method += " (tokenizer unavailable)"
        return estimate_tokens(words, settings.estimate_factor), method

    def _estimate(self, ctx: SensorContext, settings: TokenCounterSettings) -> list[Reading]:
        payload = ctx.payload
        if not settings.estimate or payload is None:
            return []
        text_in = payload_text(payload.input_redacted)
        text_out = payload_text(payload.output_redacted)
        if not (text_in.strip() or text_out.strip()):
            return []
        n_in, method = self.count(text_in, settings)
        n_out, _ = self.count(text_out, settings)
        est = n_in + n_out
        if est == 0:
            return []
        state = self.services.session_stats.get(ctx.span.session_id)
        state.estimated_by_span[ctx.span.span_id] = est
        api = self._api(settings)
        if api is not None:
            if api.enabled:
                span_id = ctx.span.span_id

                def apply(n: int, _state=state, _base=n_out) -> None:
                    # the API count replaces this span's estimate in the session total
                    _state.estimated_by_span[span_id] = n + _base

                api.submit(text_in, apply)
                method += "; anthropic_api count pending (replaces it in the session total)"
            else:
                method += f"; anthropic_api off ({api.reason})"
        readings = [
            Reading(
                label=ESTIMATED_LABEL,
                value=float(est),
                severity=Severity.INFO,
                confidence=0.5,
                evidence=Evidence(
                    field="payload",
                    start=0,
                    end=0,
                    excerpt=(
                        f"≥ ≈{est} tokens (estimated with {method}; input={n_in} output={n_out}; "
                        "lower bound — captured text omits system prompt, history and tool "
                        "definitions; not priced)"
                    ),
                ),
            )
        ]
        spike = self._spike(ctx, settings)
        if spike is not None:
            readings.append(spike)
        return readings

    def _spike(self, ctx: SensorContext, settings: TokenCounterSettings) -> Reading | None:
        state = self.services.session_stats.get(ctx.span.session_id)
        if SPIKE_FLAG in state.flags:
            return None
        agent = agent_of(ctx.span, ctx)
        baseline = self.services.history.baseline(agent, "tokens")
        if baseline is None or baseline.sessions < settings.min_prior_sessions:
            return None
        if baseline.median <= 0:
            return None
        ratio = state.tokens / baseline.median
        estimated = state.estimated_tokens
        uses_estimate = False
        if ratio <= settings.spike_factor:
            # D-16: estimates are lower bounds, so exact + estimated above the threshold means
            # the real total is above it too; the evidence says the spike used estimates.
            if estimated <= 0:
                return None
            ratio = (state.tokens + estimated) / baseline.median
            if ratio <= settings.spike_factor:
                return None
            uses_estimate = True
        state.flags.add(SPIKE_FLAG)
        excerpt = (
            f"session tokens={state.tokens} agent median={baseline.median:g} "
            f"over {baseline.sessions} sessions"
        )
        if uses_estimate:
            excerpt = (
                f"session tokens ≥ ≈{state.tokens + estimated} (exact={state.tokens}, "
                f"estimated={estimated} from captured text, a lower bound) agent "
                f"median={baseline.median:g} over {baseline.sessions} sessions; "
                "spike computed with estimated tokens"
            )
        return Reading(
            label="token_spike",
            value=round(ratio, 2),
            severity=Severity(settings.spike_severity),
            confidence=min(1.0, 0.7 + 0.1 * (ratio - settings.spike_factor)),
            evidence=Evidence(field="session", start=0, end=0, excerpt=excerpt),
        )


@dataclass
class TokenTotals:
    input: int = 0
    output: int = 0
    cache_read: int = 0
    cache_write: int = 0
    calls: int = 0

    @property
    def total(self) -> int:
        return self.input + self.output + self.cache_read + self.cache_write

    def add(self, span: SpanRecord) -> None:
        self.input += span.input_tokens or 0
        self.output += span.output_tokens or 0
        self.cache_read += span.cache_read or 0
        self.cache_write += span.cache_write or 0
        self.calls += 1


@dataclass
class TokenRollup:
    session: TokenTotals
    by_endpoint: dict[str, TokenTotals]
    by_model: dict[str, TokenTotals]


def rollup_tokens(spans: Iterable[SpanRecord]) -> TokenRollup:
    """Sum token fields by endpoint and by model (spans without token data are skipped)."""
    session = TokenTotals()
    by_endpoint: dict[str, TokenTotals] = {}
    by_model: dict[str, TokenTotals] = {}
    for span in spans:
        if token_counts(span) is None:
            continue
        session.add(span)
        by_endpoint.setdefault(span.endpoint_id or "unfitted", TokenTotals()).add(span)
        by_model.setdefault(span.model or "unknown", TokenTotals()).add(span)
    return TokenRollup(session, by_endpoint, by_model)
