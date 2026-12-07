"""Agent tools, framework-agnostic (docs/DESIGN.md §7).

Each tool is `fn(session, **args) -> dict`, JSON-serialisable, never raises. `call()` dispatches by name and is what
the raw loop, the LangGraph agent and the evals all use, so every runner sees exactly the same tools.

`call()` is also the tool guard (Week 2):
1. unknown tool name -> `unknown_tool` with the list of tools;
2. arguments are normalised (JSON string -> object, a single edit -> [edit], null optional args dropped, 400.0 -> 400)
   and validated against the same JSON schema the model is given (`TOOL_SCHEMAS`): required keys, types (a bool is
   never an integer), enums, ranges, unknown keys, and each edit against its op. Unknown ops, keys, clash ids and
   element ids come back with the closest allowed value ("did you mean 'move'?");
3. the scene is checked for broken data (non-finite or absurd coordinates) -> `bad_scene`;
4. the tool runs under a wall-clock limit (LUNA_TOOL_TIMEOUT_S, default 10 s) -> `tool_timeout`;
5. any exception inside a tool -> `tool_failed` (type logged, no stack trace in the model's message).

Error shape (kept flat so older readers of `result["error"]` as a string still work):
    {"ok": false, "error": "<message>", "code": "<code>", "hint": "<what to send instead>",
     "field": "edits[0].dz", "did_you_mean": "...", "allowed": [...]}   # field/did_you_mean/allowed when known
A result without an "error" key is a success. Note that try_fix's own `ok: false` (no "error" key) means "the
geometry did not verify this fix", which is an answer, not a tool error.
"""
from __future__ import annotations

import difflib
import json
import logging
import math
import os
import threading
from dataclasses import dataclass, field

from . import geometry
from .scene import Scene, load_scene

log = logging.getLogger("luna.tools")

VERDICTS = ("fixed", "no_verified_fix", "needs_clarification")
MAX_OPTIONS = 3
NEIGHBOUR_MM = 1000
DEFAULT_TOOL_TIMEOUT_S = 10.0
MAX_SECTION_MM = 10_000  # resize width/height upper bound: nothing in a ceiling void is 10 m across
MAX_COORD_MM = 1_000_000_000  # scene coordinates beyond 1000 km are broken data


def _err(code: str, message: str, hint: str | None = None, field: str | None = None, **extra) -> dict:
    """A structured tool error. `error` stays a plain string for older readers; the rest is for the model/evals."""
    out = {"ok": False, "error": message, "code": code}
    if hint:
        out["hint"] = hint
    if field:
        out["field"] = field
    out.update({k: v for k, v in extra.items() if v is not None})
    return out


@dataclass
class Session:
    scene: Scene
    submission: dict | None = None
    tries: list[dict] = field(default_factory=list)

    @classmethod
    def for_scene(cls, scene_id: str) -> "Session":
        return cls(load_scene(scene_id))

    @property
    def done(self) -> bool:
        return self.submission is not None


def _clash(session: Session, clash_id) -> geometry.Clash | None:
    return geometry.clash_by_id(session.scene, str(clash_id)) if clash_id else None


def _no_clash(session: Session, clash_id, field: str = "clash_id") -> dict:
    ids = [c.id for c in geometry.detect(session.scene)]
    guess = difflib.get_close_matches(str(clash_id).strip().upper(), ids, n=1, cutoff=0.5) if clash_id else []
    if not ids:
        return _err("unknown_clash", f"no clash {clash_id!r}: this scene has no open clashes",
                    "there is nothing to fix; submit_options with verdict 'needs_clarification' or stop", field,
                    allowed=[])
    return _err("unknown_clash", f"no clash {clash_id!r}; call list_clashes to see the ids"
                + (f" (did you mean {guess[0]!r}?)" if guess else ""),
                f"use one of: {', '.join(ids[:20])}", field, did_you_mean=guess[0] if guess else None,
                allowed=ids[:20])


def list_clashes(session: Session) -> dict:
    s = session.scene
    out = []
    for c in geometry.detect(s):
        d = c.to_dict()
        d["a_name"], d["b_name"] = s.elements[c.a].name, s.elements[c.b].name
        out.append(d)
    return {"ok": True, "scene": s.id, "title": s.title, "clashes": out,
            "note": "Use inspect_clash for details. Fix one clash at a time." if out
            else "No open clashes in this scene: there is nothing to fix."}


def inspect_clash(session: Session, clash_id: str) -> dict:
    s = session.scene
    c = _clash(session, clash_id)
    if c is None:
        return _no_clash(session, clash_id)
    hints = []
    elements = {}
    for el_id in (c.a, c.b):
        el = s.elements[el_id]
        elements[el_id] = el.to_dict()
        if el.system == "structure":
            hints.append(f"{el_id} ({el.name}) is structure: never move or resize it. Move the service, resize it, or use a web opening if the beam allows one.")
            if el.openings:
                hints.append(f"{el_id} allows web openings up to {el.openings.max_size_mm} mm, along its {el.axis}-axis between {el.openings.zone[0]} and {el.openings.zone[1]}, within the middle half of its depth (z {el.box.min[2] + (el.box.max[2] - el.box.min[2]) // 4}-{el.box.max[2] - (el.box.max[2] - el.box.min[2]) // 4}).")
            continue
        below = el.box.min[2] - s.void_bottom
        above = s.void_top - el.box.max[2]
        rule = []
        if el.fixed_z:
            rule.append("fixed level (gravity fall): it may move sideways only, dz must be 0")
        if el.can_resize:
            w, h = el.cross_section()
            rule.append(f"may be resized: keep area >= 95% of {w}x{h} and aspect <= 4:1; bottom and centre line stay fixed")
        hints.append(f"{el_id} ({el.name}) has {below} mm of void below it and {above} mm above it." + (" " + "; ".join(rule) + "." if rule else ""))
    neighbours = []
    for other in s.elements.values():
        if other.id in (c.a, c.b):
            continue
        g = min(geometry.gap(other.box, s.elements[c.a].box), geometry.gap(other.box, s.elements[c.b].box))
        if g <= NEIGHBOUR_MM:
            neighbours.append({"id": other.id, "name": other.name, "system": other.system, "kind": other.kind,
                               "box": other.box.to_dict(), "gap_to_clash_mm": g})
    neighbours.sort(key=lambda n: n["gap_to_clash_mm"])
    return {"ok": True, "clash": c.to_dict(), "elements": elements, "void": {"bottom": s.void_bottom, "top": s.void_top},
            "required_clearance_mm": c.required_mm, "neighbours": neighbours, "hints": hints,
            "edit_format": {"move": {"op": "move", "element": "ID", "dx": 0, "dy": 0, "dz": -100},
                            "resize": {"op": "resize", "element": "ID", "width": 800, "height": 300},
                            "opening": {"op": "opening", "host": "BEAM_ID", "through": "ID"}}}


def _edit_list(edits):
    """Accept edits as a list, a single dict, or a JSON string of either. Returns a list, or None if unreadable."""
    if isinstance(edits, str):
        try:
            edits = json.loads(edits)
        except json.JSONDecodeError:
            return None
    if isinstance(edits, dict):
        edits = [edits]
    return edits if isinstance(edits, list) else None


def try_fix(session: Session, clash_id: str, edits: list) -> dict:
    c = _clash(session, clash_id)
    if c is None:
        return _no_clash(session, clash_id)
    edits = _edit_list(edits)
    if edits is None:
        return _err("bad_arguments", "edits must be a JSON list of edit objects", _EDITS_HINT, "edits")
    result = geometry.verify(session.scene, c.a, c.b, edits)
    session.tries.append({"clash_id": c.id, "edits": edits, "ok": result["ok"]})
    return result


def submit_options(session: Session, verdict: str, message: str, clash_id: str | None = None,
                   options: list | None = None) -> dict:
    if session.done:
        return _err("already_submitted", "already submitted; stop now", "do not call any more tools")
    if verdict not in VERDICTS:
        return _err("bad_arguments", f"verdict must be one of {', '.join(VERDICTS)}; got {verdict!r}", field="verdict", allowed=list(VERDICTS))
    if not isinstance(message, str) or not message.strip():
        return _err("bad_arguments", "message is required: a short plain-language note for the coordinator", field="message")
    options = options or []
    if isinstance(options, str):
        try:
            options = json.loads(options)
        except json.JSONDecodeError:
            return _err("bad_arguments", "options must be a JSON list", field="options")
    if isinstance(options, dict):
        options = [options]
    if not isinstance(options, list):
        return _err("bad_arguments", "options must be a list of {title, edits, why}", field="options")
    c = _clash(session, clash_id)
    if verdict != "needs_clarification" and c is None:
        return {**_no_clash(session, clash_id), "error": f"clash_id {clash_id!r} not found; call list_clashes"}
    checked = []
    if verdict == "fixed":
        if not options:
            return _err("bad_arguments", "verdict 'fixed' needs 1 to 3 options, each with title, edits and why", field="options")
        if len(options) > MAX_OPTIONS:
            return _err("bad_arguments", f"give at most {MAX_OPTIONS} options, best first", field="options")
        failures = []
        for i, opt in enumerate(options, start=1):
            edits = _edit_list(opt.get("edits")) if isinstance(opt, dict) else None
            if not edits:
                failures.append(f"option {i}: missing edits (give a list of edit objects)")
                continue
            r = geometry.verify(session.scene, c.a, c.b, edits)
            if not r["ok"]:
                failures.append(f"option {i} ({opt.get('title', '')}): {r['summary']}")
                continue
            checked.append({"title": str(opt.get("title", f"Option {i}")), "edits": edits,
                            "why": str(opt.get("why", "")), "verified": True})
        if failures:
            return _err("option_not_verified", "rejected: every option must pass try_fix first. " + " ".join(failures), "try_fix each option and submit only those that return ok: true")
    elif options:
        return _err("bad_arguments", f"verdict '{verdict}' must not include options", "drop options, or use verdict 'fixed'", "options")
    session.submission = {"verdict": verdict, "clash_id": c.id if c else None, "options": checked,
                          "message": message.strip()}
    return {"ok": True, "accepted": True, "verdict": verdict, "options": len(checked), "note": "Submitted. Stop now."}


TOOLS = {"list_clashes": list_clashes, "inspect_clash": inspect_clash, "try_fix": try_fix,
         "submit_options": submit_options}

_EDIT = {
    "type": "object",
    "description": "One edit. move: {op:'move', element, dx, dy, dz} in mm. resize: {op:'resize', element, width, height} in mm. opening: {op:'opening', host, through}.",
    "properties": {
        "op": {"type": "string", "enum": ["move", "resize", "opening"]},
        "element": {"type": "string"},
        "dx": {"type": "integer", "minimum": -geometry.MAX_SHIFT_MM, "maximum": geometry.MAX_SHIFT_MM},
        "dy": {"type": "integer", "minimum": -geometry.MAX_SHIFT_MM, "maximum": geometry.MAX_SHIFT_MM},
        "dz": {"type": "integer", "minimum": -geometry.MAX_SHIFT_MM, "maximum": geometry.MAX_SHIFT_MM},
        "width": {"type": "integer", "minimum": 1, "maximum": MAX_SECTION_MM},
        "height": {"type": "integer", "minimum": 1, "maximum": MAX_SECTION_MM},
        "host": {"type": "string"}, "through": {"type": "string"},
    },
    "required": ["op"],
    "additionalProperties": False,
}
# Keys each op takes (the flat _EDIT schema above is what the model sees; this is the per-op contract).
EDIT_KEYS = {"move": {"required": ("element",), "optional": ("dx", "dy", "dz")},
             "resize": {"required": ("element", "width", "height"), "optional": ()},
             "opening": {"required": ("host", "through"), "optional": ()}}
_EDITS_HINT = ('send edits as a list, e.g. [{"op": "move", "element": "D1", "dx": 0, "dy": 0, "dz": -200}]; '
               'ops: move {element, dx, dy, dz}, resize {element, width, height}, opening {host, through}')

TOOL_SCHEMAS = [
    {"type": "function", "function": {
        "name": "list_clashes", "description": "List every clash in the scene with its id, the two elements and how bad it is.",
        "parameters": {"type": "object", "properties": {}, "additionalProperties": False}}},
    {"type": "function", "function": {
        "name": "inspect_clash", "description": "Details of one clash: both elements, rules (movable, fixed level, resize, openings), void limits, nearby elements and hints.",
        "parameters": {"type": "object", "properties": {"clash_id": {"type": "string"}}, "required": ["clash_id"],
                       "additionalProperties": False}}},
    {"type": "function", "function": {
        "name": "try_fix", "description": "Check a candidate fix with geometry. Returns ok, target_resolved, violations, new_clashes and a summary. Always try a fix before submitting it.",
        "parameters": {"type": "object", "properties": {
            "clash_id": {"type": "string"},
            "edits": {"type": "array", "items": _EDIT, "minItems": 1, "description": "Edits applied in order."}},
            "required": ["clash_id", "edits"], "additionalProperties": False}}},
    {"type": "function", "function": {
        "name": "submit_options", "description": "FINAL STEP. Submit 1-3 verified options (verdict 'fixed'), or say no verified fix exists ('no_verified_fix'), or ask the coordinator a question ('needs_clarification'). Options are re-verified; unverified ones are rejected.",
        "parameters": {"type": "object", "properties": {
            "verdict": {"type": "string", "enum": list(VERDICTS)},
            "clash_id": {"type": "string"},
            "options": {"type": "array", "maxItems": MAX_OPTIONS, "items": {"type": "object", "properties": {
                "title": {"type": "string"}, "edits": {"type": "array", "items": _EDIT, "minItems": 1},
                "why": {"type": "string"}},
                "required": ["title", "edits", "why"], "additionalProperties": False}},
            "message": {"type": "string", "description": "Plain-language note for the coordinator (or the question to ask)."}},
            "required": ["verdict", "message"], "additionalProperties": False}}},
]


# ---------------------------------------------------------------- argument validation

class _Bad(Exception):
    """A validation failure; carries the fields of the structured error."""

    def __init__(self, message: str, field: str | None = None, hint: str | None = None, code: str = "bad_arguments",
                 **extra):
        super().__init__(message)
        self.message, self.field, self.hint, self.code, self.extra = message, field, hint, code, extra

    def result(self) -> dict:
        return _err(self.code, self.message, self.hint, self.field, **self.extra)


# Keys models use that difflib would not match to the real ones.
KEY_SYNONYMS = {"type": "op", "action": "op", "kind": "op", "operation": "op", "id": "element",
                "element_id": "element", "elem": "element", "target": "element", "x": "dx", "y": "dy", "z": "dz",
                "delta_x": "dx", "delta_y": "dy", "delta_z": "dz", "w": "width", "h": "height", "beam": "host",
                "host_id": "host", "service": "through", "clash": "clash_id", "clashid": "clash_id",
                "edit": "edits", "changes": "edits", "fixes": "edits", "option": "options", "note": "message",
                "msg": "message", "text": "message", "status": "verdict", "result": "verdict", "name": "title",
                "reason": "why", "rationale": "why"}
_FIELD_HINTS = {"clash_id": 'a clash id from list_clashes, e.g. "C1"',
                "element": 'an element id from inspect_clash, e.g. "D1"', "host": 'the beam id, e.g. "B1"',
                "through": 'the service id, e.g. "D1"', "dx": "a whole number of mm, e.g. -200",
                "dy": "a whole number of mm, e.g. -200", "dz": "a whole number of mm, e.g. -200",
                "width": "a whole number of mm, e.g. 800", "height": "a whole number of mm, e.g. 300",
                "message": "a short plain-language note", "title": "a short title", "why": "one sentence"}
_JSON_TYPE = {"string": "a string", "integer": "an integer", "array": "a list", "object": "an object",
              "boolean": "true or false"}


def _suggest(word, allowed) -> str | None:
    if not isinstance(word, str) or not allowed:
        return None
    low = word.strip().lower()
    for a in allowed:
        if a.lower() == low:
            return a
    if KEY_SYNONYMS.get(low) in allowed:
        return KEY_SYNONYMS[low]
    hit = difflib.get_close_matches(low, list(allowed), n=1, cutoff=0.6)
    return hit[0] if hit else None


def _leaf(path: str) -> str:
    return path.rsplit(".", 1)[-1].split("[", 1)[0]


def _hint(path: str) -> str | None:
    h = _FIELD_HINTS.get(_leaf(path))
    return f"send {_leaf(path)} as {h}" if h else None


def _show(v) -> str:
    s = repr(v)
    return s if len(s) <= 60 else s[:57] + "..."


def _check_type(value, schema: dict, path: str):
    """Type, enum and range check for a scalar. Returns the normalised value (a whole float becomes an int)."""
    t = schema.get("type")
    if t == "integer":
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise _Bad(f"{path} must be an integer, got {_show(value)}", path, _hint(path))
        if isinstance(value, float):
            if not math.isfinite(value) or not value.is_integer():
                raise _Bad(f"{path} must be a finite whole number, got {_show(value)}", path, _hint(path))
            value = int(value)
        lo, hi = schema.get("minimum"), schema.get("maximum")
        if (lo is not None and value < lo) or (hi is not None and value > hi):
            raise _Bad(f"{path} must be between {lo} and {hi}, got {value}", path,
                       (f"a service shifts at most {geometry.MAX_SHIFT_MM} mm on any axis; a bigger move is a "
                        "re-route, so try another fix or submit no_verified_fix")
                       if _leaf(path) in ("dx", "dy", "dz") else _hint(path), minimum=lo, maximum=hi)
    elif t == "string":
        if not isinstance(value, str):
            raise _Bad(f"{path} must be a string, got {_show(value)}", path, _hint(path))
    elif t == "boolean":
        if not isinstance(value, bool):
            raise _Bad(f"{path} must be true or false, got {_show(value)}", path)
    if "enum" in schema and value not in schema["enum"]:
        guess = _suggest(value, schema["enum"])
        raise _Bad(f"{path} must be one of {', '.join(schema['enum'])}; got {_show(value)}"
                   + (f" (did you mean {guess!r}?)" if guess else ""), path, f"use one of {', '.join(schema['enum'])}",
                   allowed=list(schema["enum"]), did_you_mean=guess)
    return value


def _as_list(value, path: str, hint: str | None = None) -> list:
    """Accept a list, a single object, or a JSON string of either (the forms models send)."""
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except json.JSONDecodeError:
            raise _Bad(f"{path} must be a JSON list, got the text {_show(value)}", path, hint) from None
    if isinstance(value, dict):
        value = [value]
    if not isinstance(value, list):
        raise _Bad(f"{path} must be a list, got {_show(value)}", path, hint)
    return value


def _check_edit(edit, path: str, session: Session) -> dict:
    if not isinstance(edit, dict):
        raise _Bad(f"{path} must be an edit object, got {_show(edit)}", path, _EDITS_HINT)
    if "op" not in edit:
        alias = next((k for k in edit if KEY_SYNONYMS.get(str(k).lower()) == "op"), None)
        guess = geometry.suggest_op(edit.get(alias)) if alias else None
        msg = (f"{path} uses {alias!r} but the key must be 'op'" if alias else f"{path} has no 'op'")
        msg += "; allowed ops: move, resize, opening" + (f"; did you mean {{\"op\": {guess!r}}}?" if guess else "")
        raise _Bad(msg, f"{path}.op", _EDITS_HINT, allowed=list(EDIT_KEYS), did_you_mean=guess)
    op = edit["op"]
    if op not in EDIT_KEYS:
        guess = geometry.suggest_op(op)
        raise _Bad(f"unknown op {_show(op)} in {path}; allowed: {', '.join(EDIT_KEYS)}"
                   + (f"; did you mean {guess!r}?" if guess else ""), f"{path}.op", _EDITS_HINT,
                   allowed=list(EDIT_KEYS), did_you_mean=guess)
    spec = EDIT_KEYS[op]
    allowed = ("op", *spec["required"], *spec["optional"])
    out = {"op": op}
    for k, v in edit.items():
        if k == "op":
            continue
        if k not in allowed:
            guess = _suggest(str(k), allowed)
            if op == "opening" and k == "element":
                guess = "through"
            other = next((o for o, sp in EDIT_KEYS.items() if k in sp["required"] + sp["optional"]), None)
            msg = f"{path}: key {k!r} is not allowed for op {op!r}; allowed keys: {', '.join(allowed)}"
            if guess:
                msg += f"; did you mean {guess!r}?"
            elif other:
                msg += f" ({k!r} belongs to op {other!r})"
            raise _Bad(msg, f"{path}.{k}", _EDITS_HINT, allowed=list(allowed), did_you_mean=guess)
        if v is None and k in spec["optional"]:
            continue
        out[k] = _check_type(v, _EDIT["properties"][k], f"{path}.{k}")
    for k in spec["required"]:
        if k not in out:
            raise _Bad(f"{path} (op {op!r}) is missing {k!r}; op {op!r} needs {', '.join(spec['required'])}",
                       f"{path}.{k}", _EDITS_HINT)
    for k in ("element", "host", "through"):
        if k in out and out[k] not in session.scene.elements:
            guess = geometry.suggest_element(session.scene, out[k])
            ids = list(session.scene.elements)
            raise _Bad(f"unknown element {out[k]!r} in {path}.{k}" + (f"; did you mean {guess!r}?" if guess else ""),
                       f"{path}.{k}", "use an element id from inspect_clash (the clash's a/b or its neighbours)",
                       code="unknown_element", did_you_mean=guess, allowed=ids if len(ids) <= 30 else None)
    return out


def _check(value, schema: dict, path: str, session: Session, tool: str | None = None):
    """Validate `value` against the subset of JSON schema the tool schemas use; returns the normalised value."""
    if schema is _EDIT:
        return _check_edit(value, path, session)
    t = schema.get("type")
    if t == "object":
        where = tool or path
        if not isinstance(value, dict):
            raise _Bad(f"{where} must be a JSON object, got {_show(value)}", path or None)
        props = schema.get("properties", {})
        out = {}
        for k, v in value.items():
            sub = f"{path}.{k}" if path else str(k)
            if k not in props:
                guess = _suggest(str(k), props)
                raise _Bad(f"{where}: unknown argument {k!r}; "
                           + (f"allowed: {', '.join(props)}" if props else "it takes no arguments")
                           + (f"; did you mean {guess!r}?" if guess else ""), sub,
                           "remove it" if not guess else f"rename it to {guess!r}",
                           allowed=list(props), did_you_mean=guess)
            if v is None and k not in schema.get("required", ()):
                continue  # models send null for "not given"
            out[k] = _check(v, props[k], sub, session)
        for k in schema.get("required", ()):
            if k not in out:
                sub = f"{path}.{k}" if path else k
                raise _Bad(f"{where} is missing required argument {k!r}" if tool
                           else f"{path} is missing {k!r}", sub, _hint(sub) or f"add {k!r}")
        return out
    if t == "array":
        hint = _EDITS_HINT if _leaf(path) == "edits" else None
        value = _as_list(value, path, hint)
        lo, hi = schema.get("minItems"), schema.get("maxItems")
        if lo is not None and len(value) < lo:
            raise _Bad(f"{path} must have at least {lo} item(s), got {len(value)}", path, hint)
        if hi is not None and len(value) > hi:
            raise _Bad(f"{path} must have at most {hi} item(s), got {len(value)}", path,
                       f"keep the best {hi}" if _leaf(path) == "options" else hint, maximum=hi)
        return [_check(v, schema["items"], f"{path}[{i}]", session) for i, v in enumerate(value)]
    return _check_type(value, schema, path)


def validate(session: Session, name: str, args) -> tuple[dict | None, dict | None]:
    """(normalised_args, None) if the call matches the tool's schema, else (None, structured_error)."""
    schema = next(s["function"]["parameters"] for s in TOOL_SCHEMAS if s["function"]["name"] == name)
    try:
        return _check(args, schema, "", session, tool=name), None
    except _Bad as bad:
        return None, bad.result()


def _scene_problem(scene) -> dict | None:
    """Broken scene data (missing/odd element, non-finite or absurd coordinates) as a `bad_scene` error, or None."""
    els = getattr(scene, "elements", None)
    if not isinstance(els, dict):
        return _err("bad_scene", "the scene has no element list", "the model data is broken; stop and report it")
    for el_id, el in els.items():
        try:
            coords = [*el.box.min, *el.box.max]
            good = len(coords) == 6 and all(
                not isinstance(v, bool) and isinstance(v, (int, float)) and math.isfinite(v) and abs(v) < MAX_COORD_MM
                for v in coords)
        except (AttributeError, TypeError):
            good = False
        if not good:
            return _err("bad_scene", f"element {el_id!r} has broken geometry (missing or non-finite coordinates)",
                        "the model data is broken; submit_options with verdict 'needs_clarification' and say which "
                        "element is broken", field=str(el_id))
    return None


# ---------------------------------------------------------------- dispatch

def tool_timeout_s() -> float:
    """LUNA_TOOL_TIMEOUT_S, read on every call; <= 0 runs tools inline with no limit."""
    try:
        return float(os.getenv("LUNA_TOOL_TIMEOUT_S", DEFAULT_TOOL_TIMEOUT_S))
    except ValueError:
        return DEFAULT_TOOL_TIMEOUT_S


def _run(fn, session: Session, args: dict, timeout: float) -> tuple[str, object]:
    """Run a tool, in a daemon thread when there is a time limit. Returns ("ok", result) | ("raised", exc) |
    ("timeout", None). Limitation: Python cannot kill a thread, so a timed-out tool keeps running in the
    background (daemon, so it never blocks exit) and could still record a try or a submission when it ends."""
    if timeout <= 0:
        try:
            return "ok", fn(session, **args)
        except Exception as ex:  # noqa: BLE001 - a tool must never crash the agent
            return "raised", ex
    box: dict = {}

    def target():
        try:
            box["result"] = fn(session, **args)
        except BaseException as ex:  # noqa: BLE001
            box["exc"] = ex

    t = threading.Thread(target=target, name="luna-tool", daemon=True)
    t.start()
    t.join(timeout)
    if t.is_alive():
        return "timeout", None
    return ("raised", box["exc"]) if "exc" in box else ("ok", box.get("result"))


def call(session: Session, name: str, args) -> dict:
    """Dispatch a tool call: validate, run under a time limit, never raise."""
    fn = TOOLS.get(name)
    if fn is None:
        guess = _suggest(str(name), list(TOOLS))
        return _err("unknown_tool", f"unknown tool {name!r}; tools are {', '.join(TOOLS)}"
                    + (f" (did you mean {guess!r}?)" if guess else ""), f"call one of: {', '.join(TOOLS)}",
                    allowed=list(TOOLS), did_you_mean=guess)
    if isinstance(args, str):
        try:
            args = json.loads(args or "{}")
        except json.JSONDecodeError:
            return _err("bad_json", f"arguments for {name} must be a JSON object; could not parse {_show(args)}",
                        "send valid JSON with double-quoted keys")
    if not isinstance(args, dict):
        return _err("bad_arguments", f"arguments for {name} must be a JSON object, got {_show(args)}",
                    "send an object of named arguments")
    problem = _scene_problem(session.scene)
    if problem:
        return problem
    args, bad = validate(session, name, args)
    if bad:
        return bad
    timeout = tool_timeout_s()
    status, out = _run(fn, session, args, timeout)
    if status == "timeout":
        log.warning("tool %s timed out after %.1f s", name, timeout)
        return _err("tool_timeout", f"{name} took longer than {timeout:g} s and was abandoned",
                    "try a smaller change or a different approach; do not repeat the same call")
    if status == "raised":
        log.error("tool %s raised %s", name, type(out).__name__, exc_info=out)
        return _err("tool_failed", f"{name} failed inside the tool ({type(out).__name__}); this is not an "
                    "argument error", "retry once; if it fails again, try another approach or submit_options "
                    "with verdict 'no_verified_fix'")
    if not isinstance(out, dict):
        log.error("tool %s returned %s instead of a dict", name, type(out).__name__)
        return _err("tool_failed", f"{name} returned no result", "retry once or try another approach")
    return out


def schemas(names: list[str] | None = None) -> list[dict]:
    return [s for s in TOOL_SCHEMAS if names is None or s["function"]["name"] in names]
