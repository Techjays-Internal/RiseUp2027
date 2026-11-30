"""Model client: one OpenAI-compatible client for every backend.

Both backends speak the OpenAI Chat Completions API, including tool calls, so
the agent code never changes. ``LLM_BACKEND`` in ``.env`` picks one:

- ``subapi``: a local SubAPI gateway (github.com/arjun-techjays/subAPI) that
  runs requests through a signed-in Claude Code or Codex CLI. For development
  while no API key is available.
- ``gemini``: the Gemini API through Google's OpenAI-compatible endpoint
  (beta), with ``GEMINI_API_KEY``.

See DECISIONS.md, "Model backends".
"""
import os
from dataclasses import dataclass

GEMINI_BASE_URL = 'https://generativelanguage.googleapis.com/v1beta/openai/'
SUBAPI_BASE_URL = 'http://127.0.0.1:8787/v1'

BACKENDS = ('subapi', 'gemini')
LOOPS = ('pydantic', 'raw')   # AGENT_LOOP: the PydanticAI agent (default) or the raw week-1 loop


class ConfigError(ValueError):
    """The .env settings cannot produce a working client."""


@dataclass(frozen=True)
class LLMConfig:
    backend: str
    base_url: str
    api_key: str
    model: str
    timeout: float
    max_retries: int


def load_config(env=None) -> LLMConfig:
    """Builds the client settings from environment variables (defaults: SubAPI)."""
    env = os.environ if env is None else env
    backend = env.get('LLM_BACKEND', 'subapi').strip().lower()
    if backend not in BACKENDS:
        raise ConfigError(f"LLM_BACKEND must be one of {', '.join(BACKENDS)}, not {backend!r}")

    if backend == 'gemini':
        api_key = env.get('GEMINI_API_KEY', '').strip()
        if not api_key:
            raise ConfigError('LLM_BACKEND=gemini needs GEMINI_API_KEY in .env')
        return LLMConfig(
            backend='gemini',
            base_url=env.get('GEMINI_BASE_URL', GEMINI_BASE_URL),
            api_key=api_key,
            model=env.get('GEMINI_MODEL', 'gemini-4-hydrogen'),
            timeout=float(env.get('LLM_TIMEOUT_SECONDS', '120')),
            max_retries=int(env.get('LLM_MAX_RETRIES', '2')),
        )

    # SubAPI: 'local-dev' is its placeholder key while gateway auth is off. Retries
    # stay at 0 by default: SubAPI asks clients not to retry (it wastes the allowance),
    # and a request can wait in its queue before running, hence the longer timeout.
    return LLMConfig(
        backend='subapi',
        base_url=env.get('SUBAPI_BASE_URL', SUBAPI_BASE_URL),
        api_key=env.get('SUBAPI_API_KEY', '').strip() or 'local-dev',
        model=env.get('SUBAPI_MODEL', 'claude'),
        timeout=float(env.get('LLM_TIMEOUT_SECONDS', '150')),
        max_retries=int(env.get('LLM_MAX_RETRIES', '0')),
    )


def load_agent_loop(env=None) -> str:
    """Which agent loop to run, from ``AGENT_LOOP`` (default: pydantic)."""
    env = os.environ if env is None else env
    loop = env.get('AGENT_LOOP', 'pydantic').strip().lower()
    if loop not in LOOPS:
        raise ConfigError(f"AGENT_LOOP must be one of {', '.join(LOOPS)}, not {loop!r}")
    return loop


def make_client(config: LLMConfig):
    """An OpenAI SDK client pointed at the configured backend."""
    from openai import OpenAI

    return OpenAI(base_url=config.base_url, api_key=config.api_key,
                  timeout=config.timeout, max_retries=config.max_retries)
