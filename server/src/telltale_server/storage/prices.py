"""Model price table for span and session cost (DECISIONS.md M03-Q1).

A vendored, pinned snapshot of LiteLLM's public model-price map (``prices/litellm_prices.json``,
source and commit in its ``_source`` key) plus a local overrides file (``prices.yaml``).
Unknown models cost ``None`` and are warned about once per model.
"""

from __future__ import annotations

import json
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import structlog
import yaml

log = structlog.get_logger(__name__)

HERE = Path(__file__).parent
SNAPSHOT_PATH = HERE / "prices" / "litellm_prices.json"
OVERRIDES_PATH = HERE / "prices.yaml"


@dataclass(frozen=True)
class ModelPrice:
    input: float
    output: float
    cache_read: float | None = None
    cache_write: float | None = None

    @classmethod
    def from_entry(cls, entry: dict[str, Any]) -> ModelPrice:
        return cls(
            input=float(entry["input_cost_per_token"]),
            output=float(entry["output_cost_per_token"]),
            cache_read=entry.get("cache_read_input_token_cost"),
            cache_write=entry.get("cache_creation_input_token_cost"),
        )


class PriceTable:
    def __init__(
        self,
        snapshot: dict[str, dict[str, Any]] | None = None,
        overrides: dict[str, dict[str, Any]] | None = None,
        aliases: dict[str, str] | None = None,
        source: dict[str, Any] | None = None,
    ):
        self._snapshot = {k.lower(): v for k, v in (snapshot or {}).items()}
        self._overrides = {k.lower(): v for k, v in (overrides or {}).items()}
        self._aliases = {k.lower(): v.lower() for k, v in (aliases or {}).items()}
        self.source = source or {}
        self.warned: set[str] = set()
        self._lock = threading.Lock()

    @classmethod
    def load(
        cls, overrides_path: str | Path | None = None, snapshot_path: str | Path | None = None
    ) -> PriceTable:
        snap = json.loads(Path(snapshot_path or SNAPSHOT_PATH).read_text(encoding="utf-8"))
        over = yaml.safe_load(Path(overrides_path or OVERRIDES_PATH).read_text("utf-8")) or {}
        return cls(
            snapshot=snap.get("models", {}),
            overrides=over.get("models") or {},
            aliases=over.get("aliases") or {},
            source=snap.get("_source", {}),
        )

    def lookup(self, model: str | None, provider: str | None = None) -> ModelPrice | None:
        if not model:
            return None
        name = model.strip().lower()
        candidates = [name]
        if "/" in name:
            candidates.append(name.split("/", 1)[1])
        elif provider:
            candidates.append(f"{provider.lower()}/{name}")
        for cand in list(candidates):
            if cand in self._aliases:
                candidates.append(self._aliases[cand])
        for cand in candidates:
            entry = self._overrides.get(cand) or self._snapshot.get(cand)
            if entry and "input_cost_per_token" in entry and "output_cost_per_token" in entry:
                return ModelPrice.from_entry(entry)
        return None

    def cost(
        self,
        model: str | None,
        provider: str | None = None,
        *,
        input_tokens: int | None = None,
        output_tokens: int | None = None,
        cache_read: int | None = None,
        cache_write: int | None = None,
    ) -> float | None:
        """USD cost of one call, or None when the model is unknown or there are no tokens."""
        if not model or (input_tokens is None and output_tokens is None):
            return None
        price = self.lookup(model, provider)
        if price is None:
            with self._lock:
                if model not in self.warned:
                    self.warned.add(model)
                    log.warning("prices.unknown_model", model=model, provider=provider)
            return None
        total = (input_tokens or 0) * price.input + (output_tokens or 0) * price.output
        if cache_read:
            total += cache_read * (
                price.cache_read if price.cache_read is not None else price.input
            )
        if cache_write:
            total += cache_write * (
                price.cache_write if price.cache_write is not None else price.input
            )
        return round(total, 10)
