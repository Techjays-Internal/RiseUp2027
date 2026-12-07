"""Builds the case file for an order and carries out one of its options (docs/case-file-mode.md).

Code does the fixed work the model drives step by step in skills mode: one read returns the order's
facts plus every action the policy allows right now, and `act` runs one of them through the existing
write tool, so that tool's guards and policy re-checks are what actually decide.
"""

from __future__ import annotations

import importlib
from typing import Any

from pydantic import BaseModel

# The tools package first: it loads the skills, which import it back (see tools/registry.py).
from ..tools import handlers
from ..tools.guards import error, owned_order
from ..tools.schemas import OrderArgs
from ..tools.session import Session
from ..tools.spec import ToolSpec
from ..skills import SKILLS
from .model import Option, SkillCase

NOTE = "Offer only the options listed. Handing over to a person (escalate) is always available."


def collect_cases(s: Session, order: dict) -> dict[str, SkillCase]:
    """Each registered skill's contribution, by skill name. A skill without a case module adds nothing.
    A case module that fails is traced and skipped: one broken skill must not hide the others' options."""
    cases: dict[str, SkillCase] = {}
    for name in SKILLS:
        module = f"support_agent.skills.{name}.case"
        try:
            cases[name] = importlib.import_module(module).build(s, order)
        except ModuleNotFoundError as e:
            if e.name != module:  # the module exists but one of its own imports is broken
                raise
        except Exception as e:
            s.tracer.log("error", where="case_builder", message=f"{name}: {type(e).__name__}: {e}")
            cases[name] = SkillCase(not_available=[
                f"The {name} options for this order could not be worked out. If the request is about "
                f"that, offer to hand it to a person."])
    return cases


def _options(cases: dict[str, SkillCase]) -> dict[str, Option]:
    """Options by ID, in skill order. IDs are '<skill>.<action>...', so a clash is a bug in a case module."""
    options: dict[str, Option] = {}
    for case in cases.values():
        for option in case.options:
            if option.id in options:
                raise RuntimeError(f"Duplicate case option id '{option.id}'")
            options[option.id] = option
    return options


def build_case(s: Session, order: dict) -> dict:
    """The case file for an order the customer owns (`order` comes from guards.owned_order)."""
    facts = handlers.get_order(s, OrderArgs(order_id=order["id"]))  # same fields as get_order, one source
    if not facts.get("ok"):
        return facts
    cases = collect_cases(s, order)
    return {
        "ok": True,
        "order": {k: v for k, v in facts.items() if k != "ok"},
        "facts": {name: case.facts for name, case in cases.items() if case.facts},
        "options": [o.public() for o in _options(cases).values()],
        "not_available": [line for case in cases.values() for line in case.not_available],
        "guidance": [line for case in cases.values() for line in case.guidance],
        "note": NOTE + (PREPARE_NOTE if any(case.options for case in cases.values()) else ""),
    }


PREPARE_NOTE = (" Before you offer an option to the customer, prepare it by calling act with its id in this "
                "same turn; then ask them to confirm.")


def open_case(s: Session, a: Any) -> dict:
    order, err = owned_order(s, a.order_id)  # P1
    return err or build_case(s, order)


def _write_tool(option: Option) -> ToolSpec:
    for spec in SKILLS[option.skill].tools:
        if spec.name == option.tool and spec.writes:
            return spec
    raise RuntimeError(f"Option '{option.id}' names '{option.tool}', which is not a write tool of '{option.skill}'")


def _prepare(s: Session, a: Any) -> tuple[Option | None, ToolSpec | None, BaseModel | None, dict | None]:
    """Steps 1-5 of `act`: (option, tool, validated tool args, None) or (None, None, None, error).
    Raises pydantic's ValidationError if the customer's input does not fit the tool (e.g. a short address)."""
    order, err = owned_order(s, a.order_id)  # P1
    if err:
        return None, None, None, err
    options = _options(collect_cases(s, order))  # rebuilt now: nothing is trusted from open_case
    option = options.get(a.action_id)
    if option is None:
        if not options:
            return None, None, None, error(
                f"Order {order['id']} has no options right now, so '{a.action_id}' can't be done. "
                "Explain why from the case file, or offer to hand over to a person (escalate).",
                valid_action_ids=[])
        return None, None, None, error(
            f"'{a.action_id}' is not an option for order {order['id']} right now. "
            f"Valid action_id values: {', '.join(options)}.", valid_action_ids=list(options))
    given = {name: (getattr(a, name, None) or "").strip() for name in option.requires}
    missing = [name for name, value in given.items() if not value]
    if missing == ["note"]:  # the agent writes this one itself; there is nothing to ask the customer for
        return None, None, None, error(
            f"'{option.id}' needs a written summary in note (what was checked and what it showed). "
            f"Write it, then call act with it.", missing=missing)
    if missing:
        return None, None, None, error(
            f"'{option.id}' needs {', '.join(missing)} from the customer. Ask for it, then call act "
            f"with it.", missing=missing)
    spec = _write_tool(option)
    raw = {"order_id": order["id"], **option.args, **given}
    if "note" in spec.args.model_fields:
        raw["note"] = a.note
    return option, spec, spec.args.model_validate(raw), None


def check_act(s: Session, a: Any) -> dict | None:
    """Run before `act` is prepared (P3): an offer the customer says yes to must be one that can run."""
    _, spec, args, err = _prepare(s, a)
    if err or spec.check is None:
        return err
    return spec.check(s, args)


def act(s: Session, a: Any) -> dict:
    """Carry out one option. The P3 gate already ran on `act`, so the underlying handler is called directly."""
    option, spec, args, err = _prepare(s, a)
    if err:
        return err
    return {**spec.fn(s, args), "action_id": option.id}
