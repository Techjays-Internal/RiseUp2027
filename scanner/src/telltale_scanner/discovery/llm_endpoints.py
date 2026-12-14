"""LLM endpoint detector: raw HTTP to model APIs, local model URLs and base-URL env names.

HTTP calls that hit a known model host or local model server are model calls (rule). HTTP
calls to anything else that look strongly model-like (prompt, completion, temperature, ...)
are marked ``unknown`` for the LLM fallback; the rest are left to the sink mapper.
"""

from __future__ import annotations

import ast
import re

from telltale_core.models import AgentReport
from telltale_scanner.discovery.common import (
    UNKNOWN,
    DiscoveryContext,
    agent_report,
    classify_sink,
)
from telltale_scanner.discovery.source import SourceFile

AGENT = "discover.llm_endpoints"

MODEL_HOSTS = re.compile(
    r"(api\.openai\.com|\.openai\.azure\.com|api\.anthropic\.com|generativelanguage\.googleapis"
    r"\.com|aiplatform\.googleapis\.com|bedrock-runtime\.|api\.mistral\.ai|api\.cohere\.(?:ai|com)"
    r"|api\.groq\.com|api\.together\.(?:xyz|ai)|openrouter\.ai|api\.deepseek\.com"
    r"|api\.fireworks\.ai|api\.perplexity\.ai|api\.x\.ai|inference\.huggingface\.co"
    r"|api-inference\.huggingface\.co)",
    re.IGNORECASE,
)
LOCAL_MODEL = re.compile(
    r"(localhost|127\.0\.0\.1|0\.0\.0\.0|host\.docker\.internal)(:(11434|1234|8000|8080|5000))?"
    r"/(api/(generate|chat|embeddings)|v1/(chat/)?completions|v1/messages|v1/embeddings)",
    re.IGNORECASE,
)
OLLAMA_PORT = re.compile(r"(localhost|127\.0\.0\.1):11434", re.IGNORECASE)
BASE_URL_ENV = re.compile(
    r"^(OPENAI_(API_)?BASE(_URL)?|ANTHROPIC_BASE_URL|AZURE_OPENAI_ENDPOINT|LITELLM_\w*URL|"
    r"OLLAMA_(HOST|BASE_URL)|\w*_(LLM|MODEL|INFERENCE|GATEWAY|COMPLETION)S?_(URL|ENDPOINT|HOST|BASE))$"
)
HINTS = (
    "prompt",
    "completion",
    "completions",
    "generate",
    "llm",
    "inference",
    "gateway",
    "max_tokens",
    "temperature",
    "chat",
    "model",
    "top_p",
    "embedding",
    "tokens",
)
_HINT_RES = [re.compile(rf"(?<![A-Za-z]){re.escape(h)}(?![A-Za-z])", re.IGNORECASE) for h in HINTS]
UNKNOWN_HINT_THRESHOLD = 3
ENV_GETTERS = frozenset({"os.getenv", "os.environ.get", "getenv", "environ.get"})


def _strings(node: ast.AST) -> list[str]:
    return [
        n.value for n in ast.walk(node) if isinstance(n, ast.Constant) and isinstance(n.value, str)
    ]


def _env_names(tree: ast.AST) -> list[str]:
    """Env var names read via os.environ[...] / os.getenv(...) / os.environ.get(...)."""
    names = []
    for n in ast.walk(tree):
        if (
            isinstance(n, ast.Subscript)
            and ast.unparse(n.value).endswith("environ")
            and isinstance(n.slice, ast.Constant)
            and isinstance(n.slice.value, str)
        ):
            names.append(n.slice.value)
        elif (
            isinstance(n, ast.Call)
            and ast.unparse(n.func) in ENV_GETTERS
            and n.args
            and isinstance(n.args[0], ast.Constant)
            and isinstance(n.args[0].value, str)
        ):
            names.append(n.args[0].value)
    return names


def hint_score(sf: SourceFile, symbol: str) -> tuple[int, list[str]]:
    """Distinct model-like words in the symbol, its class and its source."""
    parts = [symbol, sf.symbol_source(symbol)]
    if "." in symbol:
        cls = symbol.rsplit(".", 1)[0]
        parts += [cls, sf.symbol_source(f"{cls}.__init__")]
    text = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", "\n".join(parts))
    text = text.replace("_", " ").replace("max tokens", "max_tokens").replace("top p", "top_p")
    hits = [h for h, rx in zip(HINTS, _HINT_RES, strict=True) if rx.search(text)]
    return len(hits), hits


def _context_strings(sf: SourceFile, symbol: str) -> list[str]:
    """String literals the call can see: the function, its class and module constants."""
    out = []
    s = sf.symbol(symbol)
    if s is not None:
        out += _strings(s.node)
        if "." in symbol:
            init = sf.symbol(symbol.rsplit(".", 1)[0])
            if init is not None:
                out += _strings(init.node)
    for node in sf.tree.body:  # module-level constants
        if isinstance(node, ast.Assign | ast.AnnAssign):
            out += _strings(node)
    return out


def run(ctx: DiscoveryContext) -> AgentReport:
    idx = ctx.index
    with agent_report(AGENT, {"files": len(idx.sources)}) as rb:
        for sf in idx.code_files():
            for env in sorted(set(_env_names(sf.tree))):
                if BASE_URL_ENV.match(env):
                    rb.find("base_url_env", sf, None, env, name=env)
            for call in sf.calls:
                if classify_sink(sf, call) != "network":
                    continue
                symbol = sf.symbol_path(call.line)
                strings = [*_strings_in_call(sf, call.line), *_context_strings(sf, symbol)]
                hosts = [s for s in strings if MODEL_HOSTS.search(s)]
                local = [s for s in strings if LOCAL_MODEL.search(s) or OLLAMA_PORT.search(s)]
                if hosts or local:
                    target = (hosts or local)[0]
                    rb.find(
                        "llm",
                        sf,
                        call.line,
                        symbol,
                        confidence=0.9,
                        position="outlet",
                        layer="L3",
                        sdk="raw-http",
                        target=target[:120],
                        local=bool(local and not hosts),
                    )
                    rb.act("mark_endpoint", f"raw HTTP to model API {target[:60]}", sf.path)
                    continue
                score, hits = hint_score(sf, symbol)
                if score >= UNKNOWN_HINT_THRESHOLD:
                    rb.find(
                        UNKNOWN,
                        sf,
                        call.line,
                        symbol,
                        confidence=0.5,
                        guess="llm",
                        hints=hits,
                        callee=call.func[:120],
                        layer="L3",
                    )
                    rb.act(
                        "mark_unknown",
                        f"HTTP call with model-like hints: {', '.join(hits)}",
                        sf.path,
                    )
    return rb.report


def _strings_in_call(sf: SourceFile, line: int) -> list[str]:
    for node in ast.walk(sf.tree):
        if isinstance(node, ast.Call) and node.lineno == line:
            return _strings(node)
    return []
