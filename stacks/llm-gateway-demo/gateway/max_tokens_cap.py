"""LiteLLM pre-call hook: cap the output tokens of every chat/text completion per model group.

LiteLLM's litellm_params.max_tokens is only a default that a client overrides, so the gateway
enforces the cap here. Each model group's cap is model_info.max_tokens_cap in litellm-config.yaml
(MAX_TOKENS_CAP, default 1024, for groups without one). Requests asking for more are clamped,
requests without a limit get the cap. A non-integer limit, or n > 1 (several completions for one
request would multiply the capped output), is rejected with HTTP 400.
"""
import os

from litellm.integrations.custom_logger import CustomLogger

DEFAULT_CAP = int(os.environ.get("MAX_TOKENS_CAP", "1024"))
LIMIT_KEYS = ("max_tokens", "max_completion_tokens")
COMPLETION_CALLS = {"completion", "acompletion", "text_completion", "atext_completion"}


def group_cap(model):
    """Smallest max_tokens_cap among the deployments of a model group, else DEFAULT_CAP."""
    try:
        from litellm.proxy.proxy_server import llm_router

        deployments = llm_router.get_model_list(model_name=model) if llm_router and model else []
        caps = [int(d["model_info"]["max_tokens_cap"]) for d in deployments or [] if (d.get("model_info") or {}).get("max_tokens_cap")]
        return min(caps) if caps else DEFAULT_CAP
    except Exception:  # never fail a request because the cap lookup failed: fall back to the default
        return DEFAULT_CAP


def bad_request(message):
    """HTTP 400 the proxy returns to the client as is (the convention of LiteLLM's own pre-call hooks)."""
    from fastapi import HTTPException

    return HTTPException(status_code=400, detail={"error": message})


def as_int(key, value):
    """The integer value of a request parameter, or a 400 for anything else (strings, fractions, booleans)."""
    if isinstance(value, bool):
        raise bad_request(f"{key} must be an integer")
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, int):
        return value
    if isinstance(value, str) and value.strip().lstrip("-").isdigit():
        return int(value)
    raise bad_request(f"{key} must be an integer")


class MaxTokensCap(CustomLogger):
    async def async_pre_call_hook(self, user_api_key_dict, cache, data, call_type):
        if str(call_type) not in COMPLETION_CALLS:
            return data
        if data.get("n") is not None and as_int("n", data["n"]) > 1:
            raise bad_request("n > 1 is not allowed: send one request per completion")
        cap = group_cap(data.get("model"))
        asked = [k for k in LIMIT_KEYS if data.get(k) is not None]
        for k in asked:
            data[k] = min(as_int(k, data[k]), cap)
        if not asked:
            data["max_tokens"] = cap
        return data


max_tokens_cap = MaxTokensCap()
