"""LLM backends + a record/replay cassette.

Cassette = every LLM request/response pair is stored (keyed by a hash of model +
messages + temperature) in evidence/cassettes/<variant>.jsonl. Replaying the
cassette reproduces an entire evaluation exactly, offline, with no API key --
this is what lets someone with no cloud account and no GPU re-run our numbers
(the Week 2 'regenerate the table from committed raw results' lesson, applied
to an LLM-driven system). HolmesGPT's evals, by contrast, run against a live
cluster + live LLM (see LEARNINGS.md).
"""
import hashlib
import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path


class LLMError(Exception):
    pass


class CassetteMiss(LLMError):
    pass


def request_key(model, messages, temperature):
    return hashlib.sha256(json.dumps([model, messages, temperature], sort_keys=True).encode()).hexdigest()


class GeminiLLM:
    """Hosted model via the Gemini REST API. Key is read from env, sent in a header (never a URL)."""

    def __init__(self, model="gemini-2.5-flash-lite", min_interval=4.5, max_retries=6):
        self.model, self.min_interval, self.max_retries = model, min_interval, max_retries
        self.key = os.environ.get("GEMINI_API_KEY", "")
        if not self.key:
            raise LLMError("GEMINI_API_KEY not set (only needed to RECORD runs; replay needs no key)")
        self._last = 0.0

    def chat(self, messages, temperature=0.0):
        system = "\n\n".join(m["content"] for m in messages if m["role"] == "system")
        contents = [{"role": "model" if m["role"] == "assistant" else "user", "parts": [{"text": m["content"]}]}
                    for m in messages if m["role"] != "system"]
        body = {"systemInstruction": {"parts": [{"text": system}]}, "contents": contents,
                "generationConfig": {"temperature": temperature, "responseMimeType": "application/json", "maxOutputTokens": 1500}}
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent"
        for attempt in range(self.max_retries):
            wait = self.min_interval - (time.time() - self._last)
            if wait > 0:
                time.sleep(wait)
            self._last = time.time()
            req = urllib.request.Request(url, json.dumps(body).encode(),
                                         {"Content-Type": "application/json", "x-goog-api-key": self.key})
            t0 = time.time()
            try:
                with urllib.request.urlopen(req, timeout=60) as r:
                    data = json.load(r)
                cand = data["candidates"][0]
                text = "".join(p.get("text", "") for p in cand["content"]["parts"])
                u = data.get("usageMetadata", {})
                return {"text": text, "latency_s": round(time.time() - t0, 2),
                        "usage": {"in": u.get("promptTokenCount", 0), "out": u.get("candidatesTokenCount", 0)}}
            except urllib.error.HTTPError as e:
                if e.code in (429, 500, 503) and attempt < self.max_retries - 1:
                    time.sleep(min(60, 8 * 2 ** attempt))
                    continue
                raise LLMError(f"gemini http {e.code}")
            except (KeyError, IndexError):
                raise LLMError("gemini returned no candidates")
        raise LLMError("gemini retries exhausted")


class OpenAICompatLLM:
    """Week 2 LiteLLM gateway (local open model). GATEWAY_URL + LITELLM_MASTER_KEY from env."""

    def __init__(self, model="bos-base-qwen"):
        self.model = model
        self.url = os.environ.get("GATEWAY_URL", "http://localhost:4000").rstrip("/")
        self.key = os.environ.get("LITELLM_MASTER_KEY", "")

    def chat(self, messages, temperature=0.0):
        body = {"model": self.model, "messages": messages, "temperature": temperature, "max_tokens": 1200}
        req = urllib.request.Request(self.url + "/v1/chat/completions", json.dumps(body).encode(),
                                     {"Content-Type": "application/json", "Authorization": f"Bearer {self.key}"})
        t0 = time.time()
        try:
            with urllib.request.urlopen(req, timeout=300) as r:
                data = json.load(r)
        except Exception as e:
            raise LLMError(f"gateway error: {e}")
        u = data.get("usage", {})
        return {"text": data["choices"][0]["message"]["content"], "latency_s": round(time.time() - t0, 2),
                "usage": {"in": u.get("prompt_tokens", 0), "out": u.get("completion_tokens", 0)}}


class OllamaLLM:
    """Local open model through Ollama's native API (Week 2 serving stack, container bos-ollama).

    Uses /api/chat (not the OpenAI shim) so we can set num_ctx explicitly: Ollama's default
    context is small and silently truncates long prompts, which would quietly break triage.
    format=json + fixed seed + temperature 0 keep runs as repeatable as a sampler allows.
    """

    def __init__(self, model="qwen2.5:1.5b", num_ctx=8192):
        self.model, self.num_ctx = model, num_ctx
        self.url = os.environ.get("OLLAMA_URL", "http://localhost:11434").rstrip("/")

    def chat(self, messages, temperature=0.0):
        body = {"model": self.model, "messages": messages, "stream": False, "format": "json", "keep_alive": "30m",
                "options": {"temperature": temperature, "seed": 7, "num_ctx": self.num_ctx, "num_predict": 900}}
        req = urllib.request.Request(self.url + "/api/chat", json.dumps(body).encode(), {"Content-Type": "application/json"})
        t0 = time.time()
        last = None
        for attempt in range(3):  # Ollama occasionally answers a transient 500 when its runner restarts
            try:
                with urllib.request.urlopen(req, timeout=900) as r:
                    data = json.load(r)
                break
            except Exception as e:
                last = e
                time.sleep(4 * (attempt + 1))
        else:
            raise LLMError(f"ollama error after 3 attempts: {last}")
        return {"text": data["message"]["content"], "latency_s": round(time.time() - t0, 2),
                "usage": {"in": data.get("prompt_eval_count", 0), "out": data.get("eval_count", 0)}}


class Cassette:
    """mode='replay': serve from file, raise CassetteMiss otherwise.
       mode='record': call inner, append new pairs (existing pairs are reused)."""

    def __init__(self, path, model, inner=None, mode="replay"):
        self.path, self.model, self.inner, self.mode = Path(path), model, inner, mode
        self.entries = {}
        if self.path.exists():
            for line in self.path.read_text().splitlines():
                if line.strip():
                    e = json.loads(line)
                    self.entries[e["key"]] = e
        self.hits = self.misses = 0

    def chat(self, messages, temperature=0.0):
        k = request_key(self.model, messages, temperature)
        if k in self.entries:
            self.hits += 1
            e = self.entries[k]
            return {"text": e["text"], "latency_s": e["latency_s"], "usage": e["usage"], "cached": True}
        if self.mode == "replay" or self.inner is None:
            raise CassetteMiss(f"no recorded response for this request (key {k[:10]}) in {self.path}; "
                               "re-record with --record (needs GEMINI_API_KEY) or run the other variants")
        self.misses += 1
        r = self.inner.chat(messages, temperature)
        e = {"key": k, "model": self.model, "n_messages": len(messages), "text": r["text"],
             "latency_s": r["latency_s"], "usage": r["usage"]}
        self.entries[k] = e
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a") as f:
            f.write(json.dumps(e) + "\n")
        return dict(r, cached=False)
