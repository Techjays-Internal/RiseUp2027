"""Fault injection for manual and automated failure tests (VERDICTIQ_FAULTS / `run --fault`).

Grammar: ``item (";" item)*`` where an item is ``tool=mode`` (mode: raise | empty | malformed | badtype) or
``llm=kind:count("," kind:count)*`` (kind: timeout | http500). A typo is a ValueError, never silently ignored.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

# badtype: the tool returns a wrong-typed payload (a dict claiming "explained", with a list where a string is
# expected and a string where a number is expected) instead of an InvestigationStep.
ToolFault = Literal["raise", "empty", "malformed", "badtype"]
TOOL_MODES = ("raise", "empty", "malformed", "badtype")
LLM_KINDS = ("timeout", "http500")
FAULTABLE_TOOLS = ("find_amendment", "find_credit_note", "apply_tolerance")


@dataclass
class Faults:
    tools: dict[str, ToolFault] = field(default_factory=dict)
    llm: list[str] = field(default_factory=list)  # queue of "timeout" | "http500", consumed one per LLM attempt

    def tool_fault(self, name: str) -> str | None:
        """The fault for this tool; it applies to every call of the tool in the run (fallback included)."""
        return self.tools.get(name)

    def next_llm_fault(self) -> str | None:
        return self.llm.pop(0) if self.llm else None


def parse_faults(spec: str) -> Faults:
    out = Faults()
    for raw in (spec or "").split(";"):
        item = raw.strip()
        if not item:
            continue
        key, sep, value = (p.strip() for p in item.partition("="))
        if not sep or not key or not value:
            raise ValueError(f"bad fault {item!r}: expected tool=mode or llm=kind:count")
        if key == "llm":
            for part in value.split(","):
                kind, colon, count = (p.strip() for p in part.partition(":"))
                if kind not in LLM_KINDS or not colon or not count.isdigit() or int(count) < 1:
                    raise ValueError(f"bad LLM fault {part.strip()!r} in {item!r}: expected kind:count with kind in "
                                     f"{', '.join(LLM_KINDS)} and count >= 1")
                out.llm.extend([kind] * int(count))
        elif key not in FAULTABLE_TOOLS:
            raise ValueError(f"bad fault {item!r}: unknown tool {key!r} (use {', '.join(FAULTABLE_TOOLS)} or llm)")
        elif value not in TOOL_MODES:
            raise ValueError(f"bad fault {item!r}: unknown mode {value!r} (use {', '.join(TOOL_MODES)})")
        else:
            out.tools[key] = value  # type: ignore[assignment]
    return out
