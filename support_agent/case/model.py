"""The case-file contract: what each skill contributes to a case, and the options the agent may offer.

In case mode the agent does not load skills or call per-skill tools. Code builds one case file for an
order (facts + every action the policy allows right now) and the model picks from those options.
Design: docs/case-file-mode.md.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field


@dataclass(frozen=True)
class Option:
    """One action the policy allows for this order right now. Carried out by an existing write tool."""
    id: str                      # stable: "<skill>.<action>[.<qualifier>]", e.g. "returns.exchange.defective"
    skill: str                   # the skill that owns the rule, e.g. "returns"
    tool: str                    # existing write tool that carries it out, e.g. "resolve_case"
    args: dict                   # that tool's arguments WITHOUT order_id and note, e.g. {"reason": "defective", "action": "exchange"}
    summary: str                 # what will happen, in plain words the agent can say to the customer
    rule_ids: tuple[str, ...]    # policy rule IDs behind it, e.g. ("R4",)
    when: str = ""               # the customer situation it applies to, e.g. "the item is defective"
    needs_approval: bool = False  # P2: money out over the limit goes to a person; never say it is done
    amount_inr: int = 0          # money out, if any
    requires: tuple[str, ...] = ()  # inputs act must be given: "new_address" (from the customer), "note" (a summary the agent writes)
    until: str = ""              # last day (ISO date) the option can still be chosen, when it has a time limit

    def public(self) -> dict:
        """What the model sees: everything except the internal tool and its arguments."""
        d = asdict(self)
        d.pop("tool")
        d.pop("args")
        d["rule_ids"] = list(self.rule_ids)
        d["requires"] = list(self.requires)
        return {k: v for k, v in d.items() if v not in ("", [], 0, False)} | {"id": self.id, "summary": self.summary}


@dataclass
class SkillCase:
    """One skill's contribution to the case file for an order."""
    facts: dict = field(default_factory=dict)             # read-only facts (shipment, payments, ...), JSON-safe
    options: list[Option] = field(default_factory=list)    # actions allowed right now
    not_available: list[str] = field(default_factory=list)  # what the policy does not allow and why, with rule IDs
    guidance: list[str] = field(default_factory=list)      # short handling notes for the agent (one sentence each)
