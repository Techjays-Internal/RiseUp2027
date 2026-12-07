"""Client for a local open model served by llama.cpp's llama-server (OpenAI-compatible API).

Start the server first (serve/start_model.ps1). Only localhost is allowed, and every prompt must be
masked: a guard refuses text that still holds an email address, phone number or link. The point of this
week is that email text never leaves the machine.

Two calls:
  choice(system, user, options)  -> probability of each one-word answer, from the first token's
                                    log-probabilities (one forward pass, 1 output token: fast)
  json(system, user, schema)     -> a JSON object that must match `schema` (grammar-constrained)
  tools(messages, tools)         -> one assistant turn that may call tools (the linking agent, agent/)
All return token counts and wall time, so evals can price them.

Every call has a timeout and is retried with exponential backoff on a timeout, a dropped connection or a
5xx from the server. After the last retry it raises ModelUnavailable, which callers turn into a clean stop.
"""

from __future__ import annotations

import json
import math
import os
import time
from dataclasses import dataclass

import httpx

from .mask import assert_masked

DEFAULT_URL = os.environ.get("LOCAL_LLM_URL", "http://127.0.0.1:8091")


@dataclass
class Usage:
    prompt_tokens: int = 0
    completion_tokens: int = 0
    ms: float = 0.0


class ModelUnavailable(RuntimeError):
    """The local model server did not answer after every retry."""


class LocalLLM:
    def __init__(self, url: str = DEFAULT_URL, timeout: float = float(os.environ.get("LLM_TIMEOUT_S", 120)),
                 retries: int = 2, backoff_s: float = 1.0):
        if not url.startswith(("http://127.0.0.1", "http://localhost")):
            raise ValueError("local model only: email text must not leave this machine")
        self.url = url.rstrip("/")
        self.http = httpx.Client(timeout=timeout)
        self.retries, self.backoff_s = retries, backoff_s

    def _post(self, path: str, body: dict) -> dict:
        """POST with retries: timeouts, dropped connections and 5xx are retried with exponential backoff
        (1 s, 2 s, ...); a 4xx is our bug and is raised at once."""
        last = None
        for i in range(self.retries + 1):
            try:
                r = self.http.post(self.url + path, json=body)
                if r.status_code < 500:
                    r.raise_for_status()
                    return r.json()
                last = f"HTTP {r.status_code}"
            except (httpx.TimeoutException, httpx.TransportError) as e:
                last = type(e).__name__
            if i < self.retries:
                time.sleep(self.backoff_s * 2 ** i)
        raise ModelUnavailable(f"local model server at {self.url} failed {self.retries + 1} times ({last})")

    def model_name(self) -> str:
        r = self.http.get(self.url + "/v1/models").json()
        return os.path.basename(r["data"][0]["id"]) if r.get("data") else "unknown"

    def _chat(self, body: dict) -> tuple[dict, Usage]:
        for m in body["messages"]:          # refuse unmasked emails, phones, links: mask first (pipeline/mask.py)
            assert_masked(m.get("content") or "")       # tool results too: they are model input like any other
        t0 = time.perf_counter()
        d = self._post("/v1/chat/completions", body)
        u = d.get("usage") or {}
        return d, Usage(u.get("prompt_tokens", 0), u.get("completion_tokens", 0), (time.perf_counter() - t0) * 1000)

    def choice(self, system: str, user: str, options: tuple[str, ...]) -> tuple[dict[str, float], Usage]:
        d, u = self._chat({
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "max_tokens": 1, "temperature": 0, "logprobs": True, "top_logprobs": 20,
            "chat_template_kwargs": {"enable_thinking": False}})
        return option_probs(d["choices"][0]["logprobs"]["content"][0]["top_logprobs"], options), u

    def json(self, system: str, user: str, schema: dict, max_tokens: int = 700) -> tuple[dict, Usage]:
        d, u = self._chat({
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "max_tokens": max_tokens, "temperature": 0,
            "response_format": {"type": "json_object", "schema": schema},
            "chat_template_kwargs": {"enable_thinking": False}})
        text = d["choices"][0]["message"]["content"] or "{}"
        try:
            return json.loads(text), u
        except json.JSONDecodeError:
            return {}, u


    def tools(self, messages: list[dict], tools: list[dict], max_tokens: int = 300) -> tuple[dict, Usage]:
        """One assistant turn with tools available (OpenAI format; llama-server needs --jinja).
        Returns the assistant message: content and/or tool_calls."""
        d, u = self._chat({"messages": messages, "tools": tools, "max_tokens": max_tokens, "temperature": 0,
                           "chat_template_kwargs": {"enable_thinking": False}})
        return d["choices"][0]["message"], u


def option_probs(top_logprobs: list[dict], options: tuple[str, ...]) -> dict[str, float]:
    """Turn the first token's top log-probabilities into a probability per option.
    A token counts for an option when it is a prefix of it ("sk" -> "skip"), ignoring case/space."""
    best = {o: -1e9 for o in options}
    for t in top_logprobs:
        w = t["token"].strip().lower()
        if len(w) < 2:
            continue
        for o in options:
            if o.startswith(w):
                best[o] = max(best[o], t["logprob"])
    ex = {o: math.exp(v) for o, v in best.items()}
    tot = sum(ex.values())
    return {o: (v / tot if tot > 0 else 1 / len(options)) for o, v in ex.items()}
