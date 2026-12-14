"""LLM access through SubAPI, and structured (JSON -> Pydantic) answers.

We ask for JSON in the prompt and validate it with Pydantic instead of relying on SubAPI's
experimental native tool calls (see DECISIONS.md). One repair retry if the JSON is invalid.

Each call has a timeout (LLM_TIMEOUT_S) and is retried with backoff on errors that can go away
on their own: connection errors, timeouts, 429 (busy) and 5xx. Other errors fail at once.
"""

import json
import time

import openai
import tiktoken
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI
from pydantic import BaseModel, ValidationError

from .config import LLM_ATTEMPTS, LLM_TIMEOUT_S, estimate_cost, llm_settings
from .retry import with_retries

_ENC = tiktoken.get_encoding("cl100k_base")


class LLMOutputError(Exception):
    """The model did not return valid JSON for the schema, even after a retry."""


def make_llm() -> ChatOpenAI:
    """use_responses_api=False: LangChain sends model names containing "codex" to OpenAI's
    Responses API, which SubAPI doesn't have (501). Found 2026-12-16."""
    cfg = llm_settings()
    return ChatOpenAI(base_url=cfg["base_url"], api_key=cfg["api_key"], model=cfg["model"],
                      max_retries=0, timeout=LLM_TIMEOUT_S, use_responses_api=False)


def is_retryable_llm_error(e: Exception) -> bool:
    """Connection problems, timeouts, rate limits and server errors may pass; 4xx won't."""
    if isinstance(e, (openai.APIConnectionError, openai.APITimeoutError)):  # timeout is a subclass
        return True
    return isinstance(e, openai.APIStatusError) and (e.status_code == 429 or e.status_code >= 500)


def invoke_with_retries(llm, messages, tracer, node: str):
    """llm.invoke(messages) with backoff retries. Each retry is written to the trace."""
    def on_retry(attempt, error, delay):
        tracer.add("retry", target="llm", node=node, attempt=attempt,
                   error=f"{type(error).__name__}: {str(error)[:120]}", wait_s=delay)
    return with_retries(lambda: llm.invoke(messages), attempts=LLM_ATTEMPTS,
                        is_retryable=is_retryable_llm_error, on_retry=on_retry)


def _extract_json(text: str) -> str:
    """Cut the JSON object out of a reply that may have ``` fences or prose around it."""
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end == -1:
        raise ValueError("no JSON object in the reply")
    return text[start:end + 1]


def ask_json(llm, system: str, user: str, schema: type[BaseModel], tracer, node: str):
    """Call the model and return a validated `schema` instance. Logs every call to the tracer."""
    messages = [SystemMessage(system), HumanMessage(user)]
    for attempt in (1, 2):
        t0 = time.perf_counter()
        reply = invoke_with_retries(llm, messages, tracer, node)
        latency = time.perf_counter() - t0
        text = reply.content if isinstance(reply.content, str) else json.dumps(reply.content)

        usage = reply.usage_metadata or {}
        estimated = not usage.get("input_tokens")
        if estimated:  # SubAPI returned no usage: estimate locally and say so
            usage = {"input_tokens": sum(len(_ENC.encode(m.content)) for m in messages),
                     "output_tokens": len(_ENC.encode(text))}

        try:
            parsed = schema.model_validate_json(_extract_json(text))
            error = None
        except (ValueError, ValidationError) as e:
            parsed, error = None, str(e)[:300]

        tracer.add("llm_call", node=node, attempt=attempt, latency_s=round(latency, 2),
                   input_tokens=usage["input_tokens"], output_tokens=usage["output_tokens"],
                   tokens_estimated=estimated,
                   est_cost_usd=estimate_cost(usage["input_tokens"], usage["output_tokens"],
                                              getattr(llm, "model_name", None)),
                   reason=getattr(parsed, "reason", None), parse_error=error)
        if parsed:
            return parsed
        messages += [AIMessage(text), HumanMessage(
            f"Your reply was not valid JSON for the required format: {error}\n"
            "Reply again with ONLY the JSON object.")]
    raise LLMOutputError(f"The model did not return valid {schema.__name__} JSON: {error}")
