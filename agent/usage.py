"""One usage record per model call, for the LlmCall table.

Built with each model_call trace event; saved with the run (weather/persist.py) or, from
the CLI and evals, by `record_if_configured`. LlmCall.save() redacts and caps the text.
"""

from __future__ import annotations

import datetime as dt
import json
import logging
import os
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from agent.core import AgentResult
    from agent.llm import ModelTurn

log = logging.getLogger(__name__)

SOURCE = "weather-agent"


def _json(value: object) -> str:
    return json.dumps(value, default=str, ensure_ascii=False)


def collect(
    run_id: str, mt: ModelTurn, est: float | None, basis: str, request: tuple
) -> dict[str, object]:
    """LlmCall fields for one call; `request` is (system, messages sent, tools, model name)."""
    system, messages, tools, model_name = request
    return {
        "source": SOURCE,
        "run_id": run_id,
        "created_at": dt.datetime.now(dt.UTC),
        "model": mt.model[:80],
        "input_tokens": mt.input_tokens,
        "output_tokens": mt.output_tokens,
        "est_cost_usd": est,
        "cost_basis": basis[:40],
        "latency_ms": mt.latency_ms,
        "stop_reason": (mt.stop_reason or "")[:40],
        "prompt": _json({"system": system, "messages": messages}),
        "payload": _json({"model": model_name, "tools": tools, "settings": mt.extra}),
        "response": _json(mt.raw_content),
    }


def record_if_configured(result: AgentResult) -> int:
    """Save the run's calls if AGENT_STORE=db; return the count (0: no DB, or failed, logged)."""
    if os.environ.get("AGENT_STORE", "file").lower() != "db" or not result.llm_calls:
        return 0
    try:
        import django

        os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
        django.setup()
        from weather.usage_models import save_calls

        return save_calls(result.llm_calls)
    except Exception:  # usage is a side record: it must never break a run
        log.exception("could not record the model calls of run %s", result.run_id)
        return 0
