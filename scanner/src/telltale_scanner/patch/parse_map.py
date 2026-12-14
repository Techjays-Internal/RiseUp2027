"""``parse=`` mappings for custom model clients whose response shape Telltale doesn't know.

The mapping format is ``telltale_core.manifest.ParserMapping`` (M01 contract): dotted paths
into the call (``args.prompt``, ``result.usage.in_tok``). Steps:

1. Rules: the prompt-like parameter → ``input``, a ``model`` parameter → ``model``, the
   return value → ``output``.
2. LLM (only when ``models.scanner`` is set, within the scan budget): may add or correct
   paths (e.g. token counts inside a returned dict). Its answer is data, never trusted as-is.
3. Validation by executing every path with the SDK's own resolver (``resolve_path``) against
   a sample call: the recorded call from the verify smoke run when there is one, else a
   sample built from the signature. Paths that don't resolve are dropped; result paths
   deeper than ``result`` stay only once a recorded call proves them (verify re-checks).
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from telltale_core.manifest import ParserMapping
from telltale_scanner.naming.budget import LLMRunner
from telltale_scanner.naming.prompt import SYSTEM_PROMPT, build_prompt, safe
from telltale_scanner.patch.locate import FunctionInfo

PROMPT_PARAMS = ("prompt", "messages", "message", "text", "query", "question", "input", "content")
FIELDS = tuple(ParserMapping.model_fields)
INT_FIELDS = {"input_tokens", "output_tokens", "cache_read", "cache_write"}
_MISSING = object()


def parser_name(symbol: str) -> str:
    return re.sub(r"[^0-9A-Za-z_]+", "_", symbol).strip("_") or "parser"


def rule_mapping(fn: FunctionInfo) -> dict[str, str]:
    params = [p for p in fn.params if p not in ("self", "cls")]
    out: dict[str, str] = {}
    prompt = next((p for p in PROMPT_PARAMS if p in params), params[0] if params else None)
    if prompt:
        out["input"] = f"args.{prompt}"
    if "model" in params:
        out["model"] = "args.model"
    out["output"] = "result"
    return out


def synthetic_sample(fn: FunctionInfo) -> tuple[Any, dict[str, Any], bool]:
    """``(result, args, result_known)`` from the signature alone."""
    args = {p: f"<{p}>" for p in fn.params if p not in ("self", "cls")}
    ret = (fn.returns or "").replace(" ", "")
    if ret in ("str", "bytes"):
        return "sample", args, True
    return None, args, False


def resolve(path: str, result: Any, args: dict[str, Any]) -> Any:
    """The SDK's resolver when importable (same code as at runtime), else an equivalent."""
    try:
        from telltale._capture import resolve_path  # noqa: PLC0415 - optional (M01 SDK)

        return resolve_path(path, result, args)
    except ImportError:
        pass
    parts = path.split(".")
    node: Any = result
    if parts[0] in ("result", "args"):
        node, parts = (result if parts[0] == "result" else args), parts[1:]
    for part in parts:
        if isinstance(node, dict):
            node = node.get(part, _MISSING)
        elif isinstance(node, list | tuple) and part.lstrip("-").isdigit():
            i = int(part)
            node = node[i] if -len(node) <= i < len(node) else _MISSING
        else:
            node = getattr(node, part, _MISSING)
        if node is _MISSING:
            raise KeyError(path)
    return node


def validate(
    mapping: dict[str, str], result: Any, args: dict[str, Any], result_known: bool
) -> tuple[dict[str, str], list[str]]:
    """Keep the fields whose path resolves on the sample. Returns ``(kept, errors)``."""
    kept: dict[str, str] = {}
    errors: list[str] = []
    for field, path in mapping.items():
        if field not in FIELDS or not isinstance(path, str) or not path.strip():
            errors.append(f"{field}: not a mapping field")
            continue
        path = path.strip()
        root = path.split(".")[0]
        if root not in ("result", "args"):
            path = f"result.{path}"
            root = "result"
        if root == "result" and path != "result" and not result_known:
            errors.append(f"{field}: {path} unverified (no recorded call)")
            continue
        try:
            value = resolve(path, result, args)
        except (KeyError, IndexError, TypeError, AttributeError):
            errors.append(f"{field}: path {path} not found in the sample call")
            continue
        if field in INT_FIELDS:
            try:
                int(value)
            except (TypeError, ValueError):
                errors.append(f"{field}: {path} is not a number in the sample call")
                continue
        kept[field] = path
    return kept, errors


def recorded_sample(span_attrs: dict[str, Any]) -> tuple[Any, dict[str, Any]] | None:
    """``(result, args)`` from a smoke-run span's ``telltale.output`` / ``telltale.input``."""
    out = span_attrs.get("telltale.output")
    inp = span_attrs.get("telltale.input")
    if out is None or inp is None:
        return None
    try:
        args = json.loads(inp)
    except ValueError:
        return None
    try:
        result = json.loads(out)
    except ValueError:
        result = out
    return result, args if isinstance(args, dict) else {}


def _llm_mappings(
    runner: LLMRunner | None,
    targets: list[dict[str, Any]],
    history: dict[str, Any] | None = None,
) -> dict[str, dict[str, str]]:
    if runner is None or not runner.enabled or not targets:
        return {}
    payload: dict[str, Any] = {"parse_targets": targets}
    if history:  # H03-T03: earlier attempts, truncated to the token budget
        payload["previous_attempts"] = history
    schema = {
        "type": "object",
        "properties": {
            "mappings": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {"id": {"type": "string"}}
                    | {f: {"type": ["string", "null"]} for f in FIELDS},
                    "required": ["id"],
                },
            }
        },
        "required": ["mappings"],
    }
    task = (
        "Each target is a function that calls a language model through a custom client. For "
        "each id, give dotted paths that read the model name, provider, token counts, prompt "
        "and completion from the call: `args.<param>` reads an argument, `result.<key>...` "
        "reads the return value (list indices are numbers). Use null when the value isn't "
        "available from the arguments or the return value. Paths only, never literal values."
        + (
            " `previous_attempts` lists how earlier attempts failed verification (recent ones "
            "in full, older ones summarised); avoid paths that caused those failures."
            if history
            else ""
        )
    )
    result = runner.call("parse_mapping", build_prompt(task, payload), schema, SYSTEM_PROMPT)
    parsed = (result.parsed if result is not None else None) or {}
    ids = {t["id"] for t in targets}
    out: dict[str, dict[str, str]] = {}
    for item in parsed.get("mappings", []) if isinstance(parsed, dict) else []:
        if isinstance(item, dict) and item.get("id") in ids:
            out[item["id"]] = {
                f: str(v) for f in FIELDS if isinstance(v := item.get(f), str) and v.strip()
            }
    return out


def generate(
    targets: list[tuple[dict[str, Any], FunctionInfo, Path]],
    runner: LLMRunner | None,
    drop: dict[str, list[str]] | None = None,
    history: dict[str, Any] | None = None,
) -> tuple[dict[str, ParserMapping], list[dict[str, Any]]]:
    """Mappings for decorator steps with ``parse``. Returns ``(parsers, records)``.

    ``targets``: (step, function info, source file). ``drop``: fields verify proved wrong
    on the recorded call, per parser name (fix loop).
    """
    drop = drop or {}
    llm_in = [
        {
            "id": step["endpoint_id"],
            "symbol": step["symbol"],
            "params": [p for p in fn.params if p not in ("self", "cls")],
            "returns": fn.returns,
            "code": safe(_function_source(src, fn), 2500),
        }
        for step, fn, src in targets
    ]
    suggestions = _llm_mappings(runner, llm_in, history)
    parsers: dict[str, ParserMapping] = {}
    records: list[dict[str, Any]] = []
    for step, fn, _src in targets:
        name = parser_name(step["symbol"])
        proposed = rule_mapping(fn)
        source = "rule"
        if step["endpoint_id"] in suggestions:
            proposed = {**proposed, **suggestions[step["endpoint_id"]]}
            source = "rule+llm"
        for f in drop.get(name, []):
            proposed.pop(f, None)
        result, args, known = synthetic_sample(fn)
        kept, errors = validate(proposed, result, args, known)
        records.append(
            {
                "parser": name,
                "endpoint_id": step["endpoint_id"],
                "source": source,
                "kept": kept,
                "dropped": errors,
            }
        )
        if kept:
            parsers[name] = ParserMapping(**kept)
    return parsers, records


def _function_source(path: Path, fn: FunctionInfo, max_lines: int = 60) -> str:
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return ""
    return "\n".join(lines[fn.line - 1 : fn.line - 1 + max_lines])
