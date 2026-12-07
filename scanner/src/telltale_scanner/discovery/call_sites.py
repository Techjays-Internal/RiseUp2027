"""Call-site mapper: every model call through a known SDK.

Two engines, unioned: tree-sitter call queries matched against the per-SDK rule table
(``common.SDK_RULES``) and semgrep rules (``rules/llm_calls.yml``). A site counts only if its
file imports the SDK, which keeps generic method names (``messages.create``) honest.
"""

from __future__ import annotations

from telltale_core.models import AgentReport
from telltale_scanner.discovery.common import (
    SDK_RULES,
    DiscoveryContext,
    agent_report,
    match_sdk_call,
)

AGENT = "discover.call_sites"
_SDK_IMPORTS = {r.sdk: r for r in SDK_RULES}


def run(ctx: DiscoveryContext) -> AgentReport:
    idx = ctx.index
    with agent_report(AGENT, {"files": len(idx.sources), "semgrep": ctx.semgrep_enabled}) as rb:
        seen: dict[tuple[str, int], dict] = {}
        for sf in idx.code_files():
            for call in sf.calls:
                rule = match_sdk_call(sf, call)
                if rule is None:
                    continue
                seen[(sf.path, call.line)] = {
                    "sdk": rule.sdk,
                    "layer": rule.layer,
                    "engines": ["tree-sitter"],
                    "callee": call.func.replace("\n", "")[:120],
                }
        results, error = ctx.semgrep_results()
        if error:
            rb.error(f"semgrep: {error}")
        for r in results:
            if not r["rule"].startswith("telltale.llm."):
                continue
            sf = idx.sources.get(r["path"])
            sdk = r["metadata"].get("sdk", "")
            rule = _SDK_IMPORTS.get(sdk)
            if sf is None or rule is None or not sf.imports_any(*rule.imports):
                continue
            if rule.needs is not None and not rule.needs(sf):
                continue
            entry = seen.setdefault(
                (sf.path, r["line"]),
                {
                    "sdk": sdk,
                    "layer": r["metadata"].get("layer", rule.layer),
                    "engines": [],
                    "callee": "",
                },
            )
            if "semgrep" not in entry["engines"]:
                entry["engines"].append("semgrep")
        for (path, line), e in sorted(seen.items()):
            sf = idx.sources[path]
            symbol = sf.symbol_path(line)
            conf = 0.97 if len(e["engines"]) > 1 else 0.9
            if e["sdk"] == "langchain":
                conf -= 0.1  # generic .invoke(); file imports a chat model
            rb.find(
                "llm",
                sf,
                line,
                symbol,
                confidence=round(conf, 2),
                position="outlet",
                layer=e["layer"],
                sdk=e["sdk"],
                engines=e["engines"],
                callee=e["callee"],
                target=_model_literal(sf, line),
            )
            rb.act("mark_endpoint", f"{e['sdk']} call ({'+'.join(e['engines'])})", path)
    return rb.report


def _model_literal(sf, line: int) -> str | None:
    """The ``model=`` string literal of the call on ``line``, if any (naming context)."""
    import ast  # noqa: PLC0415

    for node in ast.walk(sf.tree):
        if isinstance(node, ast.Call) and node.lineno == line:
            for kw in node.keywords:
                if kw.arg == "model" and isinstance(kw.value, ast.Constant):
                    return str(kw.value.value)
    return None
