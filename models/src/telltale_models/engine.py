"""Decision engine: routes each question to the Telltale model, the interim injection
classifier, or the rule fallback, and never raises for valid input (fail-open).

Routing per question (DECISIONS.md D-01):
1. ``models.decision.adapter_path`` loaded and the question is in its ``serve`` list → model;
2. ``injection`` and ``models.decision.interim_path`` loaded → interim classifier;
3. otherwise → rules (``fallback=true``).
Missing or broken model files never stop the service: it starts in fallback mode.
"""

from __future__ import annotations

import time
from collections import defaultdict
from typing import Any

import structlog

from telltale_core.config import DecisionModelConfig
from telltale_models.backends import ModelLoadError, OnnxClassifier
from telltale_models.questions import QUESTION_NAMES, decide_label
from telltale_models.rules import RULES_VERSION, rule_decide
from telltale_models.schema import Decision

log = structlog.get_logger("telltale.models.engine")

Item = tuple[str, str, dict[str, Any] | None]  # (question, context, extra)


class DecisionEngine:
    def __init__(self, cfg: DecisionModelConfig) -> None:
        self.cfg = cfg
        self.model: OnnxClassifier | None = None
        self.interim: OnnxClassifier | None = None
        self.load_errors: list[str] = []
        if cfg.adapter_path:
            self.model = self._load(cfg.adapter_path, "adapter")
        if cfg.interim_path:
            self.interim = self._load(cfg.interim_path, "interim")

    def _load(self, path: str, kind: str) -> OnnxClassifier | None:
        try:
            clf = OnnxClassifier.load(path, device=self.cfg.device)
            log.info("model_loaded", kind=kind, path=path, version=clf.version)
            return clf
        except ModelLoadError as exc:
            self.load_errors.append(f"{kind}: {exc}")
            log.warning("model_missing_fallback", kind=kind, path=path, error=str(exc))
            return None

    @property
    def fallback_mode(self) -> bool:
        return self.model is None and self.interim is None

    def backend_for(self, question: str) -> OnnxClassifier | None:
        if self.model is not None and question in self.model.serve:
            return self.model
        if question == "injection" and self.interim is not None:
            return self.interim
        return None

    def threshold(self, question: str) -> float:
        return float(getattr(self.cfg.thresholds, question))

    def decide(self, question: str, context: str, extra: dict[str, Any] | None = None) -> Decision:
        return self.decide_many([(question, context, extra)])[0]

    def decide_many(self, items: list[Item]) -> list[Decision]:
        t0 = time.perf_counter()
        out: list[Decision | None] = [None] * len(items)
        groups: dict[tuple[int, str], list[int]] = defaultdict(list)
        backends: dict[int, OnnxClassifier] = {}
        for i, (q, _ctx, _extra) in enumerate(items):
            b = self.backend_for(q)
            if b is None:
                out[i] = rule_decide(q, items[i][1], items[i][2], self.threshold(q))
            else:
                backends[id(b)] = b
                groups[(id(b), q)].append(i)
        for (bid, q), idx in groups.items():
            b = backends[bid]
            try:
                results = b.predict(q, [(items[i][1], items[i][2]) for i in idx])
            except Exception as exc:  # fail-open: rules answer if inference breaks
                log.error("inference_failed_fallback", question=q, error=str(exc))
                for i in idx:
                    out[i] = rule_decide(q, items[i][1], items[i][2], self.threshold(q))
                continue
            for i, (probs, chunks) in zip(idx, results, strict=True):
                probs = {k: round(min(max(v, 0.0), 1.0), 6) for k, v in probs.items()}
                label, p = decide_label(q, probs, self.threshold(q))
                out[i] = Decision(
                    label=label,
                    probability=p,
                    labels=probs,
                    model_version=b.version,
                    fallback=False,
                    chunks=chunks,
                )
        per_item = (time.perf_counter() - t0) * 1000 / max(len(items), 1)
        for d in out:
            assert d is not None
            d.latency_ms = round(per_item, 3)
        return out  # type: ignore[return-value]

    def health(self) -> dict[str, Any]:
        primary = self.model or self.interim
        serving = {
            q: (b.version if (b := self.backend_for(q)) else RULES_VERSION) for q in QUESTION_NAMES
        }
        return {
            "status": "ok" if not self.fallback_mode and not self.load_errors else "degraded",
            "model": primary.name if primary else None,
            "model_version": primary.version if primary else RULES_VERSION,
            "adapter": (self.model.meta.get("adapter") if self.model else None),
            "device": self.cfg.device,
            "fallback_mode": self.fallback_mode,
            "questions": list(QUESTION_NAMES),
            "serving": serving,
            "interim": self.interim.version if self.interim else None,
            "load_errors": self.load_errors,
        }
