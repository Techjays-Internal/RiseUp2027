"""``DecideClient``: call the decision service with a timeout, retry once, and fall back to
the local rules (``fallback=true``) on any failure. Never raises into callers.

Retries (H03-T02): only timeouts, connection errors and 408/429/5xx are retried, with a short
backoff (``harness.fast_retry_*``, 0.05 s → 0.2 s plus jitter: this sits on the sensor path);
so is a truncated/malformed JSON body (M05-T05-B2). A 4xx goes straight to the rule fallback.

    from telltale_models.client import DecideClient
    client = DecideClient()                    # url/timeout/thresholds from models.decision
    d = client.decide("injection", tool_output, {"source_type": "web"})
"""

from __future__ import annotations

import threading
from typing import Any

import httpx
import structlog

from telltale_core.config import DecisionModelConfig, load_config
from telltale_core.retry import RetryPolicy, fast_policy, is_retryable_network, retry_call
from telltale_models.questions import QUESTION_NAMES, QUESTIONS
from telltale_models.rules import rule_decide
from telltale_models.schema import Decision

log = structlog.get_logger("telltale.models.client")


class DecideClient:
    def __init__(
        self,
        cfg: DecisionModelConfig | None = None,
        *,
        retries: int = 1,
        transport: httpx.BaseTransport | None = None,
        retry: RetryPolicy | None = None,
        sleep: Any = None,
    ) -> None:
        if cfg is None:
            try:
                cfg = load_config().models.decision
            except Exception:  # bad config must not break the host: use defaults
                cfg = DecisionModelConfig()
        self.cfg = cfg
        self.retries = retries
        self.retry = retry or fast_policy(retries)
        self._sleep = sleep
        self._http = httpx.Client(
            base_url=cfg.url.rstrip("/"), timeout=cfg.timeout_s, transport=transport
        )
        self._logged: set[str] = set()
        self._lock = threading.Lock()

    def close(self) -> None:
        self._http.close()

    def __enter__(self) -> DecideClient:
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()

    def _log_once(self, kind: str, **kw: Any) -> None:
        with self._lock:
            if kind in self._logged:
                return
            self._logged.add(kind)
        log.warning("decide_fallback", reason=kind, url=self.cfg.url, **kw)

    def _fallback(self, question: str, context: str, extra: dict[str, Any] | None) -> Decision:
        if question not in QUESTIONS:  # unknown question: neutral answer, never raise
            return Decision(
                label="unknown", probability=0.0, labels={}, model_version="none", fallback=True
            )
        try:
            return rule_decide(
                question, context or "", extra, getattr(self.cfg.thresholds, question)
            )
        except Exception as exc:  # pragma: no cover - rules are total, but stay fail-open
            self._log_once("rules_error", error=str(exc))
            q = QUESTIONS[question]
            return Decision(
                label=q.negative,
                probability=1.0,
                labels={q.negative: 1.0},
                model_version="none",
                fallback=True,
            )

    def _post(self, path: str, payload: dict[str, Any]) -> Any:
        state = {"payload": payload}

        def once() -> Any:
            resp = self._http.post(path, json=state["payload"])
            if resp.status_code in (400, 422) and _has_rule_hits(state["payload"]):
                # an older service without the additive ``extra.rule_hits`` field (H01)
                state["payload"] = _without_rule_hits(state["payload"])
                resp = self._http.post(path, json=state["payload"])
            if resp.status_code != 200:
                raise httpx.HTTPStatusError(
                    f"status {resp.status_code}", request=resp.request, response=resp
                )
            return resp.json()

        kw: dict[str, Any] = {} if self._sleep is None else {"sleep": self._sleep}
        return retry_call(once, self.retry, _retryable, what=f"decide {path}", **kw)

    @staticmethod
    def _payload(question: str, context: str, extra: dict[str, Any] | None) -> dict[str, Any]:
        body: dict[str, Any] = {"question": question, "context": context}
        if extra:
            body["extra"] = {k: v for k, v in extra.items() if v is not None}
        return body

    def decide(self, question: str, context: str, extra: dict[str, Any] | None = None) -> Decision:
        if question not in QUESTION_NAMES or not (context or "").strip():
            return self._fallback(question, context, extra)
        try:
            data = self._post("/v1/decide", self._payload(question, context, extra))
            return Decision.model_validate(data)
        except Exception as exc:
            self._log_once(type(exc).__name__, error=str(exc)[:200])
            return self._fallback(question, context, extra)

    def decide_batch(self, items: list[tuple[str, str, dict[str, Any] | None]]) -> list[Decision]:
        if not items:
            return []
        valid = [i for i, (q, c, _e) in enumerate(items) if q in QUESTION_NAMES and c.strip()]
        out = [self._fallback(*it) for it in items]
        for start in range(0, len(valid), 256):
            chunk = valid[start : start + 256]
            try:
                data = self._post(
                    "/v1/decide/batch", {"items": [self._payload(*items[i]) for i in chunk]}
                )
                results = [Decision.model_validate(r) for r in data["results"]]
                if len(results) != len(chunk):
                    raise ValueError("result count mismatch")
                for i, d in zip(chunk, results, strict=True):
                    out[i] = d
            except Exception as exc:
                self._log_once(type(exc).__name__, error=str(exc)[:200])
        return out


def _retryable(exc: BaseException) -> bool:
    """Network errors, 408/429/5xx, and a malformed JSON body (``resp.json()`` failed)."""
    return is_retryable_network(exc) or isinstance(exc, ValueError)


def _has_rule_hits(payload: dict[str, Any]) -> bool:
    items = payload.get("items") if "items" in payload else [payload]
    return any("rule_hits" in ((it or {}).get("extra") or {}) for it in items or [])


def _without_rule_hits(payload: dict[str, Any]) -> dict[str, Any]:
    def strip(item: dict[str, Any]) -> dict[str, Any]:
        extra = {k: v for k, v in (item.get("extra") or {}).items() if k != "rule_hits"}
        out = {k: v for k, v in item.items() if k != "extra"}
        if extra:
            out["extra"] = extra
        return out

    if "items" in payload:
        return {**payload, "items": [strip(it) for it in payload["items"]]}
    return strip(payload)
