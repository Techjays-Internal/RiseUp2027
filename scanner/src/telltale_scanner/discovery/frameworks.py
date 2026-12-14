"""Framework detector: agent frameworks and model SDKs in use, with versions.

Sources: ``pyproject.toml`` (PEP 621 and Poetry), ``requirements*.txt``, lock files
(``uv.lock``, ``poetry.lock``) and import statements.
"""

from __future__ import annotations

import re
import tomllib

from telltale_core.models import AgentReport
from telltale_scanner.discovery.common import DiscoveryContext, agent_report

AGENT = "discover.frameworks"

# Distribution name -> priority (lower = shown first: agent frameworks, then providers).
KNOWN: dict[str, int] = {
    "langgraph": 0,
    "openai-agents": 0,
    "claude-agent-sdk": 0,
    "crewai": 0,
    "autogen-agentchat": 0,
    "pyautogen": 0,
    "llama-index": 0,
    "pydantic-ai": 0,
    "smolagents": 0,
    "dspy": 0,
    "google-adk": 0,
    "semantic-kernel": 0,
    "haystack-ai": 0,
    "mcp": 1,
    "fastmcp": 1,
    "langchain": 1,
    "langchain-core": 2,
    "langchain-openai": 2,
    "langchain-anthropic": 2,
    "langchain-google-genai": 2,
    "langchain-community": 2,
    "litellm": 3,
    "openai": 3,
    "anthropic": 3,
    "google-genai": 3,
    "google-generativeai": 3,
    "mistralai": 3,
    "cohere": 3,
    "ollama": 3,
    "groq": 3,
    "instructor": 3,
    "bedrock": 3,
}

# Import root (or dotted prefix) -> distribution.
IMPORTS: dict[str, str] = {
    "langgraph": "langgraph",
    "claude_agent_sdk": "claude-agent-sdk",
    "crewai": "crewai",
    "autogen_agentchat": "autogen-agentchat",
    "autogen": "pyautogen",
    "llama_index": "llama-index",
    "pydantic_ai": "pydantic-ai",
    "smolagents": "smolagents",
    "dspy": "dspy",
    "google.adk": "google-adk",
    "semantic_kernel": "semantic-kernel",
    "haystack": "haystack-ai",
    "mcp": "mcp",
    "fastmcp": "fastmcp",
    "langchain": "langchain",
    "langchain_core": "langchain-core",
    "langchain_openai": "langchain-openai",
    "langchain_anthropic": "langchain-anthropic",
    "langchain_google_genai": "langchain-google-genai",
    "langchain_community": "langchain-community",
    "litellm": "litellm",
    "openai": "openai",
    "anthropic": "anthropic",
    "google.genai": "google-genai",
    "google.generativeai": "google-generativeai",
    "mistralai": "mistralai",
    "cohere": "cohere",
    "ollama": "ollama",
    "groq": "groq",
    "instructor": "instructor",
}
# `agents` is a common package name; count it only with the OpenAI Agents SDK's symbols.
AGENTS_SDK_SYMBOLS = frozenset({"Agent", "Runner", "function_tool", "handoff", "trace"})

_REQ_RE = re.compile(r"^\s*([A-Za-z0-9][A-Za-z0-9._\-]*)\s*(\[[^\]]*\])?\s*(.*)$")


def normalise(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def _parse_req(line: str) -> tuple[str, str] | None:
    line = line.split("#", 1)[0].strip()
    if not line or line.startswith(("-", "git+", "http")):
        return None
    m = _REQ_RE.match(line.split(";", 1)[0])
    if not m:
        return None
    return normalise(m.group(1)), m.group(3).strip()


def _spec_version(spec: str) -> str | None:
    """``>=0.2,<1`` → ``0.x``; ``==1.2.3`` → ``1.2.3``."""
    m = re.search(r"==\s*([0-9][^,\s]*)", spec)
    if m:
        return m.group(1)
    m = re.search(r"(?:>=|~=|>|\^)\s*([0-9]+)", spec)
    return f"{m.group(1)}.x" if m else None


def run(ctx: DiscoveryContext) -> AgentReport:
    idx = ctx.index
    with agent_report(AGENT, {"files": len(idx.files)}) as rb:
        found: dict[str, dict] = {}

        def add(name: str, source: str, file: str, version: str | None = None) -> None:
            if name not in KNOWN:
                return
            entry = found.setdefault(name, {"version": None, "sources": [], "file": file})
            if version and (entry["version"] is None or "x" in entry["version"]):
                entry["version"] = version
            if source not in entry["sources"]:
                entry["sources"].append(source)

        text = idx.read_text("pyproject.toml")
        if text:
            try:
                py = tomllib.loads(text)
            except tomllib.TOMLDecodeError as exc:
                rb.error(f"pyproject.toml unreadable: {exc}")
                py = {}
            project = py.get("project", {})
            reqs = list(project.get("dependencies", []))
            for extra in (project.get("optional-dependencies") or {}).values():
                reqs += list(extra)
            for group in (py.get("dependency-groups") or {}).values():
                reqs += [r for r in group if isinstance(r, str)]
            for r in reqs:
                parsed = _parse_req(r)
                if parsed:
                    add(parsed[0], "pyproject", "pyproject.toml", _spec_version(parsed[1]))
            poetry = (py.get("tool") or {}).get("poetry", {}).get("dependencies", {})
            for name, spec in poetry.items():
                v = spec if isinstance(spec, str) else (spec or {}).get("version", "")
                add(normalise(name), "pyproject", "pyproject.toml", _spec_version(str(v)))
        for p in sorted(idx.root.glob("requirements*.txt")):
            for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
                parsed = _parse_req(line)
                if parsed:
                    add(parsed[0], "requirements", p.name, _spec_version(parsed[1]))
        for lock in ("uv.lock", "poetry.lock"):
            ltext = idx.read_text(lock)
            if not ltext:
                continue
            try:
                data = tomllib.loads(ltext)
            except tomllib.TOMLDecodeError:
                rb.error(f"{lock} unreadable")
                continue
            for pkg in data.get("package", []):
                name = normalise(str(pkg.get("name", "")))
                if name in found or name in KNOWN:
                    add(name, "lock", lock, str(pkg.get("version")) if pkg.get("version") else None)
        for sf in idx.code_files():
            for fq in sf.imports.values():
                if fq.startswith("agents.") and fq.split(".")[1] in AGENTS_SDK_SYMBOLS:
                    add("openai-agents", "import", sf.path)
                    continue
                for prefix, dist in IMPORTS.items():
                    if fq == prefix or fq.startswith(prefix + "."):
                        add(dist, "import", sf.path)
                        break
            if "bedrock-runtime" in sf.text and sf.imports_any("boto3", "aioboto3"):
                add("bedrock", "import", sf.path)

        # A framework only listed as a dependency but never imported still counts (it may be
        # used through config); imports without a dependency entry count too.
        for name in sorted(found, key=lambda n: (KNOWN[n], n)):
            e = found[name]
            rb.find(
                "framework",
                e["file"],
                None,
                name,
                confidence=1.0 if len(e["sources"]) > 1 else 0.9,
                name=name,
                version=e["version"],
                sources=e["sources"],
            )
            rb.act("detect_framework", f"{name} via {', '.join(e['sources'])}", e["file"])
    return rb.report
