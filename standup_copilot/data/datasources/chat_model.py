"""LangChain chat model factory (talks to the local SubAPI proxy)."""
import copy
import json
import os
from typing import Any

import openai
from langchain_core.messages import AIMessage
from langchain_core.messages.tool import invalid_tool_call
from langchain_core.outputs import ChatResult
from langchain_openai import ChatOpenAI


def _is_non_object(arguments: Any) -> bool:
    """True for JSON arguments that parse to a non-empty non-object (e.g. ``[1]``).

    LangChain accepts these as tool-call args and then fails pydantic validation,
    which would turn the whole reply into an exception. Empty/falsy values
    (``""``, ``null``, ``0``) are left alone: LangChain maps them to ``{}``."""
    try:
        value = json.loads(arguments)
    except (TypeError, ValueError):
        return False  # invalid JSON: LangChain already reports it as invalid
    return bool(value) and not isinstance(value, dict)


class _ObjectArgsChatOpenAI(ChatOpenAI):
    """ChatOpenAI that reports non-object tool arguments as ``invalid_tool_calls``
    instead of raising, so the engine can feed them back like invalid JSON."""

    def _create_chat_result(
        self, response: dict | openai.BaseModel, generation_info: dict | None = None
    ) -> ChatResult:
        if not isinstance(response, dict | openai.BaseModel):
            return super()._create_chat_result(response, generation_info)
        data = copy.deepcopy(response) if isinstance(response, dict) else response.model_dump(
            exclude={"choices": {"__all__": {"message": {"parsed"}}}}, warnings=False)
        rejected: list[list[dict]] = []
        for choice in data.get("choices") or []:
            message = choice.get("message") or {}
            calls = message.get("tool_calls") or []
            bad = [c for c in calls
                   if _is_non_object((c.get("function") or {}).get("arguments"))]
            if bad:
                message["tool_calls"] = [c for c in calls if c not in bad] or None
            rejected.append(bad)
        if not any(rejected):  # the common case: hand LangChain the untouched response
            return super()._create_chat_result(response, generation_info)
        result = super()._create_chat_result(data, generation_info)
        for generation, bad in zip(result.generations, rejected):
            message = generation.message
            if bad and isinstance(message, AIMessage):
                message.invalid_tool_calls = [*message.invalid_tool_calls, *(
                    invalid_tool_call(name=c["function"].get("name"),
                                      args=c["function"].get("arguments"),
                                      id=c.get("id"),
                                      error="arguments are not a JSON object")
                    for c in bad)]
        return result


def make_chat_model(model: str | None = None) -> ChatOpenAI:
    """Reads the environment at call time; no sampling params are set."""
    return _ObjectArgsChatOpenAI(
        base_url=os.environ.get("OPENAI_BASE_URL"),
        api_key=os.environ.get("OPENAI_API_KEY"),
        model=model or os.environ.get("OPENAI_MODEL", "claude"),
        max_retries=0,
        timeout=150,
    )
