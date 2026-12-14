"""Tool and MCP mapper: tool definitions, MCP server configs and tool capabilities.

Rules: tool decorators (``@tool``, ``@function_tool``, ``@mcp.tool()``...), tool schema
literals (Anthropic ``input_schema`` / OpenAI ``{"type": "function"}``) resolved to the
function of the same name, name→function dispatch dicts, ``Agent(tools=[...])`` and MCP
config files. Each tool's body is checked for shell, file and network capabilities, which
set its kind (shell > file > tool) and position.
"""

from __future__ import annotations

import ast
import json
import re

from telltale_core.models import AgentReport
from telltale_scanner.discovery.common import (
    DiscoveryContext,
    ReportBuilder,
    agent_report,
    classify_sink,
)
from telltale_scanner.discovery.source import SourceFile, SourceIndex, Symbol, dotted

AGENT = "discover.tools"

TOOL_DECORATORS = frozenset({"tool", "function_tool", "register_tool", "tool_plain"})
FRAMEWORK_ROOTS = (
    "langchain",
    "langchain_core",
    "langgraph",
    "agents",
    "mcp",
    "fastmcp",
    "crewai",
    "pydantic_ai",
    "smolagents",
    "llama_index",
    "claude_agent_sdk",
    "autogen_core",
)
INLET_PREFIXES = (
    "read_",
    "fetch_",
    "load_",
    "get_",
    "browse_",
    "scrape_",
    "download_",
    "lookup_",
    "list_",
    "open_",
    "view_",
    "retrieve_",
)
MCP_CONFIG_FILES = (
    ".mcp.json",
    "mcp.json",
    ".cursor/mcp.json",
    ".vscode/mcp.json",
    "claude_desktop_config.json",
)
DISPATCH_NAME = re.compile(r"tool|dispatch|func|handler|registry|action", re.IGNORECASE)
SCHEMA_LIST = re.compile(r"tool|schema|function", re.IGNORECASE)  # TOOLS = [_schema("x", ...)]


def capabilities(sf: SourceFile, sym: Symbol) -> set[str]:
    caps = set()
    for call in sf.calls:
        if sym.lineno <= call.line <= sym.end_lineno:
            sink = classify_sink(sf, call)
            if sink:
                caps.add(sink)
    return caps


def kind_and_position(name: str, caps: set[str]) -> tuple[str, str]:
    if "shell" in caps:
        return "shell", "outlet"
    if "file_write" in caps:
        return "file", "outlet"
    if "file_read" in caps:
        return "file", "inlet"
    return "tool", ("inlet" if name.startswith(INLET_PREFIXES) else "outlet")


def is_telltale_captured(sf: SourceFile, sym: Symbol) -> bool:
    for d in sym.decorators:
        fq = sf.imports.get(d.split(".")[0], d)
        if (
            d.startswith("telltale.")
            or fq.startswith("telltale.capture")
            or d == "capture"
            and (sf.imports.get("capture", "").startswith("telltale"))
        ):
            return True
    return False


def _decorator_layer(sf: SourceFile, deco: str) -> str | None:
    """L2 for a framework tool decorator, L3 for an unknown one, None if not a tool decorator."""
    last = deco.rsplit(".", 1)[-1]
    if last not in TOOL_DECORATORS:
        return None
    root = deco.split(".")[0]
    fq = sf.imports.get(root, "")
    if fq.startswith(FRAMEWORK_ROOTS) or sf.imports_any(*FRAMEWORK_ROOTS):
        return "L2"
    return "L3"


def _emit_tool(
    rb: ReportBuilder,
    sf: SourceFile,
    sym: Symbol,
    how: str,
    layer: str,
    schema: dict | None = None,
    confidence: float = 0.95,
) -> None:
    caps = capabilities(sf, sym)
    kind, position = kind_and_position(sym.qualname.rsplit(".", 1)[-1], caps)
    decorated = is_telltale_captured(sf, sym)
    rb.find(
        kind,
        sf,
        sym.lineno,
        sym.qualname,
        confidence=confidence,
        position=position,
        layer=layer,
        tool=True,
        registered_by=how,
        capabilities=sorted(caps),
        tool_schema=schema,
        decorated=decorated,
        signature=sym.signature,
    )
    rb.act("mark_endpoint", f"tool via {how} ({kind})", sf.path)


def _literal(node: ast.AST) -> object | None:
    try:
        return ast.literal_eval(node)
    except (ValueError, SyntaxError, TypeError):
        return None


def _schema_tool_name(node: ast.Dict) -> tuple[str, dict | None] | None:
    keys = {
        k.value: v
        for k, v in zip(node.keys, node.values, strict=True)
        if isinstance(k, ast.Constant) and isinstance(k.value, str)
    }
    name = keys.get("name")
    if (
        isinstance(name, ast.Constant)
        and isinstance(name.value, str)
        and ("input_schema" in keys or "parameters" in keys)
    ):
        lit = _literal(node)
        return name.value, lit if isinstance(lit, dict) else None
    fn = keys.get("function")
    t = keys.get("type")
    if isinstance(t, ast.Constant) and t.value == "function" and isinstance(fn, ast.Dict):
        inner = _schema_tool_name(fn) or next(
            (
                (v.value, None)
                for k, v in zip(fn.keys, fn.values, strict=True)
                if isinstance(k, ast.Constant) and k.value == "name" and isinstance(v, ast.Constant)
            ),
            None,
        )
        if inner:
            lit = _literal(node)
            return inner[0], lit if isinstance(lit, dict) else inner[1]
    return None


def _resolve(idx: SourceIndex, sf: SourceFile, name: str) -> tuple[SourceFile, Symbol] | None:
    s = sf.symbol(name)
    if s is not None and s.kind == "function":
        return sf, s
    fq = sf.imports.get(name)
    if fq:  # imported from a repo module: from pkg.mod import fn
        mod_path = fq.rsplit(".", 1)[0].replace(".", "/") + ".py"
        target = idx.sources.get(mod_path)
        if target is not None and (ts := target.symbol(name)) is not None:
            return target, ts
    return idx.find_function(name) or _method(idx, sf, name)


def _method(idx: SourceIndex, sf: SourceFile, name: str) -> tuple[SourceFile, Symbol] | None:
    """A schema-named tool implemented as a method (``Class.<name>``, E01-T05): the one in the
    schema's own file, else the only one in the repo; ambiguous names stay unresolved."""

    def methods(f: SourceFile) -> list[Symbol]:
        return [
            s for s in f.functions() if "." in s.qualname and s.qualname.rsplit(".", 1)[1] == name
        ]

    local = methods(sf)
    if len(local) == 1:
        return sf, local[0]
    found = [(f, s) for f in idx.sources.values() for s in methods(f)]
    return found[0] if len(found) == 1 else None


def run(ctx: DiscoveryContext) -> AgentReport:
    idx = ctx.index
    with agent_report(AGENT, {"files": len(idx.sources)}) as rb:
        done: set[tuple[str, str]] = set()

        def emit(
            sf: SourceFile,
            sym: Symbol,
            how: str,
            layer: str,
            schema: dict | None = None,
            confidence: float = 0.95,
        ) -> None:
            if (sf.path, sym.qualname) in done:
                return
            done.add((sf.path, sym.qualname))
            _emit_tool(rb, sf, sym, how, layer, schema, confidence)

        # 1. decorators
        for sf in idx.code_files():
            for sym in sf.functions():
                for deco in sym.decorators:
                    layer = _decorator_layer(sf, deco)
                    if layer:
                        emit(sf, sym, f"@{deco}", layer)
                        break
        # 2. schema literals, dispatch dicts, Agent(tools=[...])
        for sf in idx.code_files():
            for node in ast.walk(sf.tree):
                if isinstance(node, ast.Dict):
                    found = _schema_tool_name(node)
                    if found:
                        hit = _resolve(idx, sf, found[0])
                        if hit:
                            emit(*hit, "tool schema", "L3", found[1])
                        else:
                            rb.error(
                                f"{sf.path}:{node.lineno}: tool schema {found[0]!r} has no "
                                "matching function"
                            )
                elif isinstance(node, ast.Assign) and isinstance(node.value, ast.Dict):
                    names = [t.id for t in node.targets if isinstance(t, ast.Name)]
                    if not any(DISPATCH_NAME.search(n) for n in names):
                        continue
                    for k, v in zip(node.value.keys, node.value.values, strict=True):
                        if (
                            isinstance(k, ast.Constant)
                            and isinstance(k.value, str)
                            and isinstance(v, ast.Name)
                        ):
                            hit = _resolve(idx, sf, v.id)
                            if hit:
                                emit(*hit, "dispatch dict", "L3", confidence=0.85)
                elif isinstance(node, ast.Assign) and isinstance(node.value, ast.List | ast.Tuple):
                    # E01-T05: schemas built by a helper, the tool name as its first argument
                    names = [t.id for t in node.targets if isinstance(t, ast.Name)]
                    if not any(SCHEMA_LIST.search(n) for n in names):
                        continue
                    for elt in node.value.elts:
                        first = elt.args[0] if isinstance(elt, ast.Call) and elt.args else None
                        if isinstance(first, ast.Constant) and isinstance(first.value, str):
                            hit = _resolve(idx, sf, first.value)
                            if hit:
                                emit(*hit, "tool schema helper", "L3", confidence=0.8)
                elif isinstance(node, ast.Call):
                    for kw in node.keywords:
                        if kw.arg == "tools" and isinstance(kw.value, ast.List | ast.Tuple):
                            for elt in kw.value.elts:
                                if isinstance(elt, ast.Name):
                                    hit = _resolve(idx, sf, elt.id)
                                    if hit:
                                        emit(*hit, f"{dotted(node.func)}(tools=)", "L3", None, 0.85)
        # 3. MCP configs
        for rel in MCP_CONFIG_FILES:
            text = idx.read_text(rel)
            if text is None:
                continue
            try:
                data = json.loads(text)
            except json.JSONDecodeError as exc:
                rb.error(f"{rel}: invalid JSON ({exc.msg})")
                continue
            servers = (
                (data.get("mcpServers") or data.get("servers") or {})
                if isinstance(data, dict)
                else {}
            )
            for name, cfg in servers.items():
                line = next(
                    (i for i, ln in enumerate(text.splitlines(), 1) if f'"{name}"' in ln), None
                )
                cfg = cfg if isinstance(cfg, dict) else {}
                target = cfg.get("url") or " ".join([cfg.get("command", ""), *cfg.get("args", [])])
                rb.find("mcp_server", rel, line, name, name=name, target=target.strip()[:160])
                rb.find(
                    "tool",
                    rel,
                    line,
                    f"mcp:{name}",
                    confidence=1.0,
                    position="inlet",
                    layer="L4",
                    tool=True,
                    registered_by="mcp config",
                    mcp_server=name,
                    target=target.strip()[:160],
                    capabilities=[],
                )
                rb.act("mark_endpoint", f"MCP server {name!r} in {rel}", rel)
    return rb.report
