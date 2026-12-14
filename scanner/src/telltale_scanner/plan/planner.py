"""Planner: the least invasive capture for each endpoint (Technical doc "planner ladder").

Rule table, tried in order per endpoint::

    proxy only (L0) → provider instrumentor (L1) → framework callback (L2)
        → @telltale.capture (L3 function) → manual span (L3, no function to decorate)

L0/L1/L2 need no code edit beyond ``telltale.init()`` at each entry point; L4 (MCP servers,
Claude Code tools) is captured by hooks. Only L3 endpoints get a decorator. The LLM is asked
only about endpoints no rule matches (an L3 call site outside any function); its answer is
validated and written as a plan entry with its justification.

Output: plan entries (one per endpoint) and an ordered list of ``PatchStep`` dicts. Every
step is one of the allowed edits: ``add_init``, ``add_decorator``, ``add_dependency``,
``env_example``, ``write_manifest`` (imports are implied by the first two).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from telltale_scanner.naming.budget import LLMRunner
from telltale_scanner.naming.prompt import SYSTEM_PROMPT, build_prompt, safe
from telltale_scanner.patch import locate

METHOD_BY_LAYER = {"L0": "proxy", "L1": "instrumentor", "L2": "framework", "L4": "hooks"}
LADDER = ("proxy", "instrumentor", "framework", "capture", "manual_span")
LLM_METHODS = ("capture", "manual_span", "skip")
PARSE_SDKS = {None, "custom", "raw-http"}  # response shape unknown → parse= mapping


class PlanError(ValueError):
    """The plan cannot be made (e.g. no entry point). The message is user-facing."""


def _step(action: str, reason: str, **kw: Any) -> dict[str, Any]:
    return {
        "action": action,
        "file": kw.get("file"),
        "symbol": kw.get("symbol"),
        "where": kw.get("where"),
        "endpoint_id": kw.get("endpoint_id"),
        "kind": kw.get("kind"),
        "parse": bool(kw.get("parse")),
        "reason": reason,
        "source": kw.get("source", "rule"),
    }


def _entry_steps(
    tree: Path, entry_points: list[dict[str, Any]], override: str | None
) -> list[dict[str, Any]]:
    """``add_init`` steps: inside a script function, else inside the ``__main__`` guard."""
    steps: list[dict[str, Any]] = []
    if override:
        file, _, func = override.partition(":")
        file = file.removeprefix("./")
        src = tree / file
        if not src.is_file():
            raise PlanError(f"--entry {override}: file not found in the repo")
        mod = locate.parse(src.read_text(encoding="utf-8", errors="replace"))
        if mod is None:
            raise PlanError(f"--entry {override}: file does not parse")
        if func:
            if func not in locate.functions(mod):
                raise PlanError(f"--entry {override}: no function {func!r} in {file}")
            return [
                _step("add_init", "entry point (--entry)", file=file, symbol=func, where="function")
            ]
        where = "main_guard" if locate.has_main_guard(mod) else "module"
        return [_step("add_init", "entry point (--entry)", file=file, where=where)]

    script_files: set[str] = set()
    for ep in entry_points:
        if ep.get("how") != "script":
            continue
        module, _, func = str(ep.get("symbol") or "").partition(":")
        file = locate.module_file(tree, module) if module else None
        func = func.split(".")[0] if func else ""
        if not file or not func or not locate.function_in_file(tree / file, func):
            continue
        script_files.add(file)
        steps.append(
            _step(
                "add_init",
                f"console script {ep.get('name') or func} → {module}:{func}",
                file=file,
                symbol=func,
                where="function",
            )
        )
    for ep in entry_points:
        if ep.get("how") == "script" or not ep.get("file") or ep["file"] in script_files:
            continue  # a guard in a file whose script function already calls init() is covered
        if any(s["file"] == ep["file"] for s in steps):
            continue
        steps.append(
            _step("add_init", f"entry point ({ep.get('how')})", file=ep["file"], where="main_guard")
        )
    return steps


def _ask_llm(
    runner: LLMRunner | None, items: list[dict[str, Any]], tree: Path
) -> dict[str, dict[str, Any]]:
    """Endpoints no rule matches: capture an enclosing function, manual span, or skip."""
    if not items or runner is None or not runner.enabled:
        return {}
    payload = {
        "plan_items": [
            {
                "id": ep["id"],
                "file": ep["file"],
                "symbol": ep["symbol"],
                "kind": ep["kind"],
                "functions": sorted(locate.functions(mod).keys())
                if (mod := locate.parse((tree / ep["file"]).read_text(errors="replace")))
                else [],
                "code": safe(_excerpt(tree / ep["file"], ep.get("line")), 1500),
            }
            for ep in items
            if ep.get("file") and (tree / ep["file"]).is_file()
        ]
    }
    if not payload["plan_items"]:
        return {}
    schema = {
        "type": "object",
        "properties": {
            "plan_items": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "id": {"type": "string"},
                        "method": {"type": "string", "enum": list(LLM_METHODS)},
                        "symbol": {"type": ["string", "null"]},
                        "justification": {"type": "string"},
                    },
                    "required": ["id", "method", "justification"],
                },
            }
        },
        "required": ["plan_items"],
    }
    task = (
        "Each item is a model or tool call site that Telltale must capture, but it is not inside "
        "a function Telltale can decorate. For each id choose: 'capture' with the qualified name "
        "of one listed enclosing function whose every call should become a span; 'manual_span' "
        "if a human must wrap the code in `with telltale.span(...)`; or 'skip' if capturing it "
        "has no value. Give a one-sentence justification."
    )
    result = runner.call("plan", build_prompt(task, payload), schema, SYSTEM_PROMPT)
    parsed = (result.parsed if result is not None else None) or {}
    out: dict[str, dict[str, Any]] = {}
    known = {i["id"]: i for i in payload["plan_items"]}
    for item in parsed.get("plan_items", []) if isinstance(parsed, dict) else []:
        if not isinstance(item, dict) or item.get("id") not in known:
            continue  # the model can only answer for the ids it was given
        method = item.get("method")
        if method not in LLM_METHODS:
            continue
        if method == "capture" and item.get("symbol") not in known[item["id"]]["functions"]:
            continue  # must name a real function in that file
        out[item["id"]] = {
            "method": method,
            "symbol": item.get("symbol"),
            "justification": str(item.get("justification") or "")[:300],
        }
    return out


def _excerpt(path: Path, line: int | None, context: int = 6) -> str:
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return ""
    if not line:
        return "\n".join(lines[:20])
    lo, hi = max(0, line - 1 - context), min(len(lines), line + context)
    return "\n".join(lines[lo:hi])


def plan_scan(
    repo_model: dict[str, Any],
    endpoints: list[dict[str, Any]],
    tree: Path,
    files: list[str],
    *,
    entry: str | None = None,
    runner: LLMRunner | None = None,
    require_entry: bool = True,
) -> dict[str, Any]:
    """Build the plan. ``tree`` is the snapshot (read-only). Raises ``PlanError``."""
    entries: list[dict[str, Any]] = []
    decorators: list[dict[str, Any]] = []
    unmatched: list[dict[str, Any]] = []
    for ep in endpoints:
        layer = ep.get("layer") or "L3"
        base = {"endpoint_id": ep["id"], "name": ep.get("name"), "layer": layer}
        if ep.get("decorated"):
            entries.append({**base, "method": "existing", "reason": "already decorated"})
            continue
        if layer in METHOD_BY_LAYER:
            method = METHOD_BY_LAYER[layer]
            why = {
                "proxy": "calls go through the LiteLLM proxy (no code edit)",
                "instrumentor": f"{ep.get('sdk') or 'provider'} instrumentor enabled by init()",
                "framework": f"{ep.get('sdk') or 'framework'} callbacks enabled by init()",
                "hooks": "captured by Claude Code / MCP hooks",
            }[method]
            entries.append({**base, "method": method, "reason": why})
            continue
        symbol = ep.get("symbol") or "<module>"
        fn = locate.function_in_file(tree / ep["file"], symbol) if ep.get("file") else None
        if fn is not None:
            if "telltale.capture" in fn.decorators:
                entries.append({**base, "method": "existing", "reason": "already decorated"})
                continue
            parse = ep["kind"] == "llm" and ep.get("sdk") in PARSE_SDKS
            entries.append(
                {**base, "method": "capture", "reason": f"L3 {ep['kind']} function: decorator"}
            )
            decorators.append(
                _step(
                    "add_decorator",
                    f"{ep['kind']} endpoint {ep.get('name') or symbol}",
                    file=ep["file"],
                    symbol=symbol,
                    endpoint_id=ep["id"],
                    kind=ep["kind"],
                    parse=parse,
                )
            )
            continue
        unmatched.append(ep)

    answers = _ask_llm(runner, unmatched, tree)
    for ep in unmatched:
        base = {"endpoint_id": ep["id"], "name": ep.get("name"), "layer": ep.get("layer") or "L3"}
        ans = answers.get(ep["id"])
        if ans and ans["method"] == "capture":
            entries.append(
                {**base, "method": "capture", "reason": ans["justification"], "source": "llm"}
            )
            decorators.append(
                _step(
                    "add_decorator",
                    ans["justification"],
                    file=ep["file"],
                    symbol=ans["symbol"],
                    endpoint_id=ep["id"],
                    kind=ep["kind"],
                    parse=ep["kind"] == "llm" and ep.get("sdk") in PARSE_SDKS,
                    source="llm",
                )
            )
        elif ans:
            entries.append(
                {**base, "method": ans["method"], "reason": ans["justification"], "source": "llm"}
            )
        else:
            entries.append(
                {
                    **base,
                    "method": "manual_span",
                    "reason": "no function to decorate at this call site; a human must wrap it "
                    "in `with telltale.span(...)`",
                }
            )

    # one decorator per function (two endpoints in one function share it; first wins)
    seen: set[tuple[str, str]] = set()
    unique: list[dict[str, Any]] = []
    for s in decorators:
        key = (s["file"], s["symbol"])
        if key not in seen:
            seen.add(key)
            unique.append(s)

    needs_code = any(
        e["method"] in {"instrumentor", "framework", "capture", "existing"} for e in entries
    )
    init_steps: list[dict[str, Any]] = []
    if needs_code or entry:
        init_steps = _entry_steps(tree, repo_model.get("entry_points") or [], entry)
        if not init_steps and require_entry:
            cands = locate.entry_candidates(tree, files, repo_model.get("loops") or [])
            listed = ", ".join(cands[:8]) or "none found"
            raise PlanError(
                'no entry point detected (no `if __name__ == "__main__":` block or console '
                f"script); candidates: {listed}. Re-run with --entry <file[:function]>"
            )
        init_steps = [s for s in init_steps if not _already_init(tree, s)]

    steps = init_steps + unique
    if steps or needs_code:
        steps += [
            _step("add_dependency", "telltale-sdk must be installed with the agent"),
            _step("env_example", "document Telltale's environment variables"),
            _step("write_manifest", "telltale.yaml: endpoints, names, sensors, parse= mappings"),
        ]
    gaps = [
        f"{e['method'].replace('_', ' ')} needed for {e['endpoint_id']} ({e.get('name')}): "
        f"{e['reason']}"
        for e in entries
        if e["method"] in {"manual_span"}
    ]
    plan = {
        "entries": entries,
        "steps": steps,
        "gaps": gaps,
        "summary": summarize(steps, entries),
    }
    return plan


def _already_init(tree: Path, step: dict[str, Any]) -> bool:
    mod = locate.parse((tree / step["file"]).read_text(encoding="utf-8", errors="replace"))
    return bool(mod and locate.has_init(mod))


def summarize(steps: list[dict[str, Any]], entries: list[dict[str, Any]] | None = None) -> str:
    inits = [s for s in steps if s["action"] == "add_init"]
    decs = [s for s in steps if s["action"] == "add_decorator"]
    parses = [s for s in decs if s["parse"]]
    parts = []
    if inits:
        parts.append("init() in " + ", ".join(sorted({Path(s["file"]).name for s in inits})))
    else:
        parts.append("init() already present" if steps else "no changes")
    parts.append(f"@capture on {len(decs)} function{'s' if len(decs) != 1 else ''}")
    parts.append(f"{len(parses)} parse mapping{'s' if len(parses) != 1 else ''}")
    manual = [e for e in entries or [] if e["method"] == "manual_span"]
    if manual:
        parts.append(f"{len(manual)} manual span{'s' if len(manual) != 1 else ''} for review")
    return ", ".join(parts)
