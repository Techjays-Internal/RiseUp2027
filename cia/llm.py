"""Thin model wrapper. The model name and URL live in .env, so a model swap is a config change."""

import json
import re
import socket
import time
from urllib.parse import urlparse

from openai import APIStatusError, OpenAI

from cia import config
from cia.tracing import Tracer


class LLMError(RuntimeError):
    """A model call failed or never returned usable JSON."""
    pass


class BudgetExceeded(LLMError):
    """The run hit its cap on model calls or cost; no further model calls are made."""
    pass


GATEWAY_HINT = "Start the model gateway first (cd subAPI && npm start), then check with: python -m cia doctor"


def gateway_problem(timeout_s: float = 3.0) -> str | None:
    """Zero-token pre-flight check: can we open a connection to the model gateway?

    Returns None when it is reachable, otherwise a message telling the user how to fix it.
    Run before any model work so a stopped gateway gives one clear error instead of a
    failed run.
    """
    url = urlparse(config.LLM_BASE_URL)
    port = url.port or (443 if url.scheme == "https" else 80)
    try:
        with socket.create_connection((url.hostname, port), timeout=timeout_s):
            return None
    except OSError as exc:
        return (f"model gateway not reachable at {config.LLM_BASE_URL} "
                f"({type(exc).__name__}). {GATEWAY_HINT}")


def parse_json(text: str) -> dict:
    """Pull the first JSON object out of a model reply (tolerates ```json fences and chatter)."""
    text = text.strip()
    fenced = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.S)
    if fenced:
        text = fenced.group(1)
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end <= start:
        raise ValueError("no JSON object found in reply")
    return json.loads(text[start:end + 1])


class LLM:
    """Model client that logs every call (tokens, latency, errors) to the run's trace."""
    def __init__(self, tracer: Tracer, model: str | None = None):
        self.tracer = tracer
        self.model = model or config.LLM_MODEL  # the eval judge may use a different model
        self.client = OpenAI(base_url=config.LLM_BASE_URL, api_key=config.LLM_API_KEY,
                             timeout=config.LLM_TIMEOUT_S, max_retries=1)

    # Gateway 5xx errors are usually a brief local hiccup (for example subAPI failing to start
    # the CLI process for a moment), so wait and retry before giving up.
    RETRY_DELAYS_S = (2, 5, 10)

    def chat(self, messages: list[dict], node: str) -> str:
        calls, cost = self.tracer.spend()
        if calls >= config.MAX_LLM_CALLS or cost >= config.MAX_COST_USD:
            msg = (f"run budget reached ({calls} model calls, ~${cost:.2f}; caps "
                   f"{config.MAX_LLM_CALLS} calls / ${config.MAX_COST_USD:.2f})")
            self.tracer.log("budget", "guard", input=node, error=msg)
            raise BudgetExceeded(msg)
        t0 = time.time()
        for attempt in range(len(self.RETRY_DELAYS_S) + 1):
            try:
                resp = self.client.chat.completions.create(model=self.model, messages=messages)
                break
            except APIStatusError as exc:
                if exc.status_code >= 500 and attempt < len(self.RETRY_DELAYS_S):
                    delay = self.RETRY_DELAYS_S[attempt]
                    self.tracer.log(node, "retry", input=f"gateway {exc.status_code}, retry in {delay}s",
                                    error=str(exc))
                    time.sleep(delay)
                    continue
                self._fail(node, messages, exc, t0)
            except Exception as exc:  # network, timeout, other errors
                self._fail(node, messages, exc, t0)
        text = resp.choices[0].message.content or ""
        usage = resp.usage
        self.tracer.log(node, "llm", input=messages[-1]["content"], output=text,
                        tokens_in=getattr(usage, "prompt_tokens", 0) or 0,
                        tokens_out=getattr(usage, "completion_tokens", 0) or 0,
                        latency_ms=int((time.time() - t0) * 1000))
        return text

    def _fail(self, node: str, messages: list[dict], exc: Exception, t0: float):
        self.tracer.log(node, "llm", input=messages[-1]["content"], error=str(exc),
                        latency_ms=int((time.time() - t0) * 1000))
        raise LLMError(f"model call failed in {node}: {exc}") from exc

    def chat_json(self, messages: list[dict], node: str, retries: int = 1) -> dict:
        """Ask for JSON; if the reply is not valid JSON, show the model its error and retry."""
        messages = list(messages)
        for attempt in range(retries + 1):
            text = self.chat(messages, node)
            try:
                return parse_json(text)
            except (ValueError, json.JSONDecodeError) as exc:
                self.tracer.log(node, "guard", input="invalid JSON from model", error=str(exc))
                if attempt == retries:
                    raise LLMError(f"{node}: model did not return valid JSON ({exc})") from exc
                messages += [
                    {"role": "assistant", "content": text},
                    {"role": "user", "content": f"Your reply was not valid JSON ({exc}). "
                                                "Reply again with ONLY one JSON object."},
                ]
        raise LLMError("unreachable")
