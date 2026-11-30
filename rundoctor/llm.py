"""LLM access through SubAPI, and structured (JSON -> Pydantic) answers.

We ask for JSON in the prompt and validate it with Pydantic instead of relying on SubAPI's
experimental native tool calls (see DECISIONS.md). One repair retry if the JSON is invalid.
"""

import json
import time

import tiktoken
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI
from pydantic import BaseModel, ValidationError

from .config import LLM_TIMEOUT_S, llm_settings

_ENC = tiktoken.get_encoding("cl100k_base")


class LLMOutputError(Exception):
    """The model did not return valid JSON for the schema, even after a retry."""


def make_llm() -> ChatOpenAI:
    cfg = llm_settings()
    return ChatOpenAI(base_url=cfg["base_url"], api_key=cfg["api_key"], model=cfg["model"],
                      max_retries=0, timeout=LLM_TIMEOUT_S)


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
        reply = llm.invoke(messages)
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
                   reason=getattr(parsed, "reason", None), parse_error=error)
        if parsed:
            return parsed
        messages += [AIMessage(text), HumanMessage(
            f"Your reply was not valid JSON for the required format: {error}\n"
            "Reply again with ONLY the JSON object.")]
    raise LLMOutputError(f"The model did not return valid {schema.__name__} JSON: {error}")
