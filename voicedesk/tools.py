"""Tool registry. A domain pack declares tools with @tool; the core enforces the rules.

Every tool says what kind it is, and the harness enforces the guardrail for that kind,
so a new domain cannot forget them:

  read     needs a verified caller (unless needs_verified=False) and runs straight away
  write    needs a verified caller (unless needs_verified=False), never runs when the model
           calls it; it is parked until the caller says yes or presses 1 (checked in code,
           see confirm.py). Two exceptions, both decided in code, not by the model:
           confirm=False for a write that is harmless to repeat (an SMS alert the caller
           just asked for), and a dry run that returns SKIP_CONFIRMATION for one call (adding
           the caller to a complaint neighbours already raised).
  verify   checks the caller's identity; the decision is made in code, not by the model
  control  call control (transfer, outcome logging, hang up), handled by the core

Tool functions take a ToolContext first; the model never sees or sets it. The account
a tool acts on comes from the verified session, never from model arguments.
"""
from __future__ import annotations

import inspect
from dataclasses import dataclass, field
from typing import Any, Callable

from pydantic import BaseModel, ValidationError, create_model

KINDS = {"read", "write", "verify", "control"}
SKIP_CONFIRMATION = "_skip_confirmation"      # key a write's dry run sets to run without a yes


class TransientToolError(Exception):
    """A failure worth retrying (a busy database, a dropped connection). The harness retries
    read tools with capped exponential backoff; anything else fails at once."""


@dataclass
class ToolSpec:
    name: str
    description: str
    fn: Callable[..., Any]
    kind: str
    needs_verified: bool
    confirm: dict[str, str] | bool | None   # language code -> confirmation prompt; False = none
    args_model: type[BaseModel]
    from_caller: tuple[str, ...] = ()       # arguments whose digits must come from the caller

    def json_schema(self) -> dict:
        """JSON schema of the arguments, cleaned of pydantic titles."""
        schema = self.args_model.model_json_schema()
        props = {}
        for key, prop in schema.get("properties", {}).items():
            prop = {k: v for k, v in prop.items() if k not in {"title", "default"}}
            # Optional[X] comes out as anyOf [X, null]; providers want plain X, not required.
            options = [o for o in prop.pop("anyOf", []) if o.get("type") != "null"]
            if options:
                prop.update(options[0])
            if prop.get("type") == "array" and "items" in prop:
                prop["items"] = {k: v for k, v in prop["items"].items() if k != "title"}
            props[key] = prop
        out = {"type": "object", "properties": props}
        if schema.get("required"):
            out["required"] = schema["required"]
        return out

    def validate(self, args: dict) -> dict:
        """Validate model-supplied arguments. Raises ValueError with a message the model can act on."""
        try:
            return self.args_model(**(args or {})).model_dump()
        except ValidationError as exc:
            problems = "; ".join(f"{'.'.join(map(str, e['loc'])) or 'arguments'}: {e['msg']}"
                                 for e in exc.errors())
            raise ValueError(problems) from None


def tool(kind: str = "read", needs_verified: bool | None = None,
         confirm: dict[str, str] | bool | None = None, name: str | None = None,
         from_caller: tuple[str, ...] = ()):
    if kind not in KINDS:
        raise ValueError(f"unknown tool kind {kind!r}")
    if kind == "write" and confirm is None:
        raise ValueError("write tools must declare confirm prompts (or confirm=False, deliberately)")

    def decorate(fn: Callable[..., Any]) -> Callable[..., Any]:
        params = list(inspect.signature(fn).parameters.values())[1:]   # drop ctx
        hints = inspect.get_annotations(fn, eval_str=True)
        fields = {p.name: (hints.get(p.name, str),
                           ... if p.default is inspect.Parameter.empty else p.default)
                  for p in params}
        fn.__tool_spec__ = ToolSpec(
            name=name or fn.__name__,
            description=inspect.cleandoc(fn.__doc__ or ""),
            fn=fn,
            kind=kind,
            needs_verified=(kind in {"read", "write"}) if needs_verified is None else needs_verified,
            confirm=confirm,
            args_model=create_model(f"{fn.__name__}_args", **fields),
            from_caller=tuple(from_caller),
        )
        return fn

    return decorate


def collect_tools(module) -> list[ToolSpec]:
    return [obj.__tool_spec__ for obj in vars(module).values() if hasattr(obj, "__tool_spec__")]


@dataclass
class ToolContext:
    """What a tool can see: the domain's database, the call session and the domain config."""
    db: Any
    session: Any
    domain: Any
    extra: dict = field(default_factory=dict)
