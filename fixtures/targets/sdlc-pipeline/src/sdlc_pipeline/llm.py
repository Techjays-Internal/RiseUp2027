"""In-house LLM client.

We talk to our model gateway over plain HTTP (OpenAI-compatible ``/chat/completions``) instead
of pulling in a vendor SDK. The client returns its own small response types, so callers never
depend on a provider's object model.

Configuration (environment):

- ``SDLC_LLM_BASE_URL``  gateway base URL, e.g. ``http://localhost:4000/v1``
- ``SDLC_LLM_API_KEY``   gateway key
- ``SDLC_LLM_MODEL``     model alias (default ``gpt-default``)
"""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Any


class LLMError(RuntimeError):
    """The gateway returned an error or an unreadable response."""


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: dict[str, Any]


@dataclass
class Usage:
    prompt_tokens: int = 0
    completion_tokens: int = 0

    @property
    def total(self) -> int:
        return self.prompt_tokens + self.completion_tokens


@dataclass
class Completion:
    model: str
    text: str
    tool_calls: list[ToolCall] = field(default_factory=list)
    usage: Usage = field(default_factory=Usage)
    finish_reason: str = "stop"

    def as_message(self) -> dict[str, Any]:
        """The assistant message to append to the conversation."""
        msg: dict[str, Any] = {"role": "assistant", "content": self.text or None}
        if self.tool_calls:
            msg["tool_calls"] = [
                {
                    "id": c.id,
                    "type": "function",
                    "function": {"name": c.name, "arguments": json.dumps(c.arguments)},
                }
                for c in self.tool_calls
            ]
        return msg


class InhouseLLM:
    """Minimal chat client for the model gateway (retries 5xx and connection errors)."""

    def __init__(
        self,
        base_url: str | None = None,
        api_key: str | None = None,
        model: str | None = None,
        *,
        timeout_s: float = 60.0,
        retries: int = 2,
        agent: str = "pipeline",
    ) -> None:
        self.base_url = (base_url or os.environ.get("SDLC_LLM_BASE_URL", "")).rstrip("/")
        self.api_key = api_key or os.environ.get("SDLC_LLM_API_KEY", "")
        self.model = model or os.environ.get("SDLC_LLM_MODEL", "gpt-default")
        self.timeout_s = timeout_s
        self.retries = retries
        self.agent = agent
        if not self.base_url:
            raise LLMError("SDLC_LLM_BASE_URL is not set")

    def complete(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        *,
        temperature: float = 0.0,
    ) -> Completion:
        """One chat completion. ``tools`` are OpenAI-style function specs."""
        body: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
        }
        if tools:
            body["tools"] = tools
        raw = self._post("/chat/completions", body)
        return self._parse(raw)

    # -- internals -------------------------------------------------------------------------
    def _post(self, path: str, body: dict[str, Any]) -> dict[str, Any]:
        data = json.dumps(body).encode()
        last: Exception | None = None
        for attempt in range(self.retries + 1):
            req = urllib.request.Request(
                self.base_url + path,
                data=data,
                method="POST",
                headers={
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {self.api_key}",
                    "X-Client": f"sdlc-pipeline/{self.agent}",
                },
            )
            try:
                with urllib.request.urlopen(req, timeout=self.timeout_s) as resp:  # noqa: S310
                    return json.loads(resp.read().decode())
            except urllib.error.HTTPError as exc:
                detail = exc.read().decode(errors="replace")[:500]
                if exc.code < 500:
                    raise LLMError(f"gateway error {exc.code}: {detail}") from None
                last = LLMError(f"gateway error {exc.code}: {detail}")
            except (urllib.error.URLError, TimeoutError, ConnectionError) as exc:
                last = exc
            if attempt < self.retries:
                time.sleep(0.5 * (attempt + 1))
        raise LLMError(f"gateway unreachable after {self.retries + 1} attempts: {last}")

    @staticmethod
    def _parse(raw: dict[str, Any]) -> Completion:
        try:
            choice = raw["choices"][0]
            msg = choice["message"]
        except (KeyError, IndexError, TypeError):
            raise LLMError(f"unexpected gateway response: {str(raw)[:300]}") from None
        calls = []
        for c in msg.get("tool_calls") or []:
            fn = c.get("function", {})
            try:
                args = json.loads(fn.get("arguments") or "{}")
            except json.JSONDecodeError:
                args = {"_raw": fn.get("arguments")}
            calls.append(ToolCall(id=c.get("id", ""), name=fn.get("name", ""), arguments=args))
        usage = raw.get("usage") or {}
        return Completion(
            model=raw.get("model", ""),
            text=msg.get("content") or "",
            tool_calls=calls,
            usage=Usage(
                prompt_tokens=int(usage.get("prompt_tokens") or 0),
                completion_tokens=int(usage.get("completion_tokens") or 0),
            ),
            finish_reason=choice.get("finish_reason") or "stop",
        )
