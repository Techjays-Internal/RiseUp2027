"""Shared pieces for discovery agents: the run context, report helper and rule tables."""

from __future__ import annotations

import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

import structlog

from telltale_core.models import AgentAction, AgentFinding, AgentReport
from telltale_core.schema import EndpointKind
from telltale_scanner.discovery.source import Call, SourceFile, SourceIndex

log = structlog.get_logger("telltale.scanner")

ENDPOINT_KINDS = frozenset(k.value for k in EndpointKind)
UNKNOWN = "unknown"  # rules could not decide; the LLM fallback may resolve it


@dataclass
class DiscoveryContext:
    """What a discovery agent may read. Agents never write to the repo."""

    index: SourceIndex
    repo_id: str
    semgrep_enabled: bool = True
    semgrep_timeout_s: float = 120.0
    _semgrep_lock: threading.Lock = field(default_factory=threading.Lock, repr=False)
    _semgrep_results: list[dict[str, Any]] | None = field(default=None, repr=False)
    _semgrep_error: str | None = field(default=None, repr=False)

    def semgrep_results(self) -> tuple[list[dict[str, Any]], str | None]:
        """Run semgrep once per scan (shared by call-site and sink mappers)."""
        from telltale_scanner.discovery import semgrep  # noqa: PLC0415 - avoid import cycle

        with self._semgrep_lock:
            if self._semgrep_results is None:
                if not self.semgrep_enabled:
                    self._semgrep_results, self._semgrep_error = [], None
                else:
                    files = [sf.path for sf in self.index.code_files()]
                    self._semgrep_results, self._semgrep_error = semgrep.run(
                        self.index.root, files, timeout_s=self.semgrep_timeout_s
                    )
            return self._semgrep_results, self._semgrep_error


class ReportBuilder:
    def __init__(self, agent: str) -> None:
        self.report = AgentReport(agent=agent, started_at=datetime.now(UTC))
        self._t0 = time.monotonic()

    def find(
        self,
        kind: str,
        sf: SourceFile | str | None,
        line: int | None,
        symbol: str | None,
        *,
        source: str = "rule",
        confidence: float = 1.0,
        **detail: Any,
    ) -> AgentFinding:
        file = sf.path if isinstance(sf, SourceFile) else sf
        f = AgentFinding(
            kind=kind,
            file=file,
            line=line,
            symbol=symbol,
            source=source,  # type: ignore[arg-type]
            confidence=confidence,
            detail=detail,
        )
        self.report.findings.append(f)
        return f

    def act(self, action: str, reason: str, file: str | None = None) -> None:
        self.report.actions.append(AgentAction(action=action, reason=reason, file=file))

    def error(self, message: str) -> None:
        self.report.errors.append(message)


@contextmanager
def agent_report(agent: str, inputs: dict[str, Any] | None = None) -> Iterator[ReportBuilder]:
    """Times an agent and turns any exception into a report error (a failing agent never
    stops the scan; the other agents' findings still count)."""
    rb = ReportBuilder(agent)
    rb.report.inputs = dict(inputs or {})
    try:
        yield rb
    except Exception as exc:  # pragma: no cover - defensive, exercised via tests of callers
        log.warning("discovery agent failed", agent=agent, error=f"{exc.__class__.__name__}: {exc}")
        rb.error(f"{exc.__class__.__name__}: {exc}")
    finally:
        rb.report.finished_at = datetime.now(UTC)


# --- SDK call-site rules (shared by the call-site mapper, topology and LLM fallback) ------


@dataclass(frozen=True)
class SdkRule:
    sdk: str  # framework name as reported (distribution name)
    imports: tuple[str, ...]  # file must import one of these modules
    suffixes: tuple[str, ...]  # resolved callee must end with one of these
    layer: str
    needs: Callable[[SourceFile], bool] | None = None  # extra file-level condition


def _imports_chat_model(sf: SourceFile) -> bool:
    return any(
        (name.startswith("Chat") or name in {"init_chat_model", "create_react_agent"})
        and fq.startswith(("langchain", "langgraph"))
        for name, fq in sf.imports.items()
    )


def _uses_bedrock(sf: SourceFile) -> bool:
    return "bedrock-runtime" in sf.text or "bedrock" in sf.text


SDK_RULES: tuple[SdkRule, ...] = (
    SdkRule(
        "openai",
        ("openai",),
        (
            "chat.completions.create",
            "chat.completions.parse",
            "beta.chat.completions.parse",
            "responses.create",
            "responses.parse",
            "completions.create",
            "embeddings.create",
        ),
        "L1",
    ),
    SdkRule(
        "anthropic",
        ("anthropic",),
        (
            "messages.create",
            "messages.stream",
            "beta.messages.create",
            "messages.count_tokens",
        ),
        "L1",
    ),
    SdkRule(
        "litellm",
        ("litellm",),
        (
            "litellm.completion",
            "litellm.acompletion",
            "litellm.embedding",
            "litellm.aembedding",
            "litellm.text_completion",
            "litellm.responses",
            "Router.completion",
            "Router.acompletion",
        ),
        "L1",
    ),
    SdkRule(
        "google-genai",
        ("google.genai", "google.generativeai"),
        (
            "models.generate_content",
            "models.generate_content_stream",
            "generate_content",
            "generate_content_async",
            "aio.models.generate_content",
        ),
        "L1",
    ),
    SdkRule(
        "bedrock",
        ("boto3", "aioboto3"),
        (
            "invoke_model",
            "invoke_model_with_response_stream",
            "converse",
            "converse_stream",
        ),
        "L1",
        needs=_uses_bedrock,
    ),
    SdkRule(
        "openai-agents",
        ("agents",),
        (
            "Runner.run",
            "Runner.run_sync",
            "Runner.run_streamed",
        ),
        "L2",
    ),
    SdkRule(
        "claude-agent-sdk",
        ("claude_agent_sdk",),
        (
            "claude_agent_sdk.query",
            "ClaudeSDKClient.query",
        ),
        "L2",
    ),
    SdkRule(
        "langchain",
        (
            "langchain",
            "langchain_core",
            "langgraph",
            "langchain_anthropic",
            "langchain_openai",
            "langchain_google_genai",
            "langchain_community",
            "langchain_aws",
            "langchain_mistralai",
            "langchain_ollama",
            "langchain_groq",
        ),
        (
            ".invoke",
            ".ainvoke",
            ".stream",
            ".astream",
            ".batch",
            ".abatch",
        ),
        "L2",
        needs=_imports_chat_model,
    ),
)


def resolve_callee(sf: SourceFile, func: str) -> str:
    """Replace a callee's first name with its import: ``completion`` → ``litellm.completion``."""
    func = "".join(func.split())
    head, _, rest = func.partition(".")
    head = head.split("(")[0]
    fq = sf.imports.get(head)
    if fq is None:
        return func
    return f"{fq}.{rest}" if rest else fq


def _strip_calls(func: str) -> str:
    """``get_model().bind_tools(T).invoke`` → ``get_model.bind_tools.invoke``."""
    out, depth = [], 0
    for ch in func:
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        elif depth == 0:
            out.append(ch)
    return "".join(out)


def match_sdk_call(sf: SourceFile, call: Call) -> SdkRule | None:
    """The SDK rule a call site matches, if any (the file must import that SDK)."""
    callee = _strip_calls(resolve_callee(sf, call.func))
    for rule in SDK_RULES:
        if not sf.imports_any(*rule.imports):
            continue
        if rule.needs is not None and not rule.needs(sf):
            continue
        for suffix in rule.suffixes:
            if suffix.startswith("."):
                if callee.endswith(suffix) and "." in callee:
                    return rule
            elif callee == suffix or callee.endswith("." + suffix):
                return rule
    return None


# --- sink rules (network, shell, file, db) ------------------------------------------------

NETWORK_MODULES = ("requests", "httpx", "aiohttp", "urllib", "urllib3")
NETWORK_METHODS = frozenset({"get", "post", "put", "patch", "delete", "request", "head", "stream"})
SHELL_CALLS = frozenset(
    {
        "subprocess.run",
        "subprocess.call",
        "subprocess.check_call",
        "subprocess.check_output",
        "subprocess.Popen",
        "os.system",
        "os.popen",
        "asyncio.create_subprocess_shell",
        "asyncio.create_subprocess_exec",
        "os.execv",
        "os.execvp",
        "pty.spawn",
    }
)
DB_MODULES = ("sqlite3", "sqlalchemy", "psycopg", "psycopg2", "pymysql", "asyncpg", "pymongo")
_WRITE_MODE = ("'w", '"w', "'a", '"a', "'x", '"x', "mode='w", 'mode="w', "mode='a", 'mode="a')


def classify_sink(sf: SourceFile, call: Call) -> str | None:
    """``network`` | ``shell`` | ``file_write`` | ``file_read`` | ``db_write`` | None."""
    callee = _strip_calls(resolve_callee(sf, call.func))
    if callee in SHELL_CALLS:
        return "shell"
    root, _, rest = callee.partition(".")
    if root in NETWORK_MODULES and sf.imports_any(root):
        last = callee.rsplit(".", 1)[-1]
        if last in NETWORK_METHODS or callee in {"urllib.request.urlopen", "urllib.urlopen"}:
            return "network"
        if rest.endswith(("Client.get", "Client.post", "AsyncClient.post", "AsyncClient.get")):
            return "network"
    if callee in {"open", "io.open", "codecs.open"}:
        args = call.text[call.text.find("(") :]
        return "file_write" if any(m in args for m in _WRITE_MODE) else "file_read"
    last = callee.rsplit(".", 1)[-1]
    if last in {"write_text", "write_bytes"}:
        return "file_write"
    if last in {"read_text", "read_bytes"}:
        return "file_read"
    if last in {"execute", "executemany", "insert_one", "insert_many", "commit"} and sf.imports_any(
        *DB_MODULES
    ):
        return "db_write"
    return None
