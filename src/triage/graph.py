"""Week 1 framework layer: the triage flow as a LangGraph graph.

    START -> triage -> check -> review -> END      (review only when a person is in the loop)

triage  the one model call: TriageAgent (Anthropic API) or SubApiAgent (SubAPI gateway on a
        Claude subscription). Only those two talk to Claude; a model swap is one argument.
check   plain-code checks that flag a record for the reviewer. They never change the record.
review  pauses the graph (a LangGraph interrupt) until a person accepts, edits or rejects.

The eval runs every mail through this same graph (without the review pause), so whatever
Week 2 adds here (tools, memory, guardrails) is scored by the same suite.
"""

import re
from dataclasses import replace
from typing import Any, Literal, TypedDict

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from triage.agent import TriageAgent, TriageRun
from triage.schema import Mail, TriageResult

REFERENCE = re.compile(r"^(SO|INV)-\d+$")


class Decision(TypedDict):
    action: Literal["accept", "edit", "reject"]
    record: dict[str, Any] | None  # the record as the person left it; None when rejected
    note: str


class TriageState(TypedDict, total=False):
    mail: Mail
    run: TriageRun
    flags: list[str]
    decision: Decision


def check_record(mail: Mail, run: TriageRun) -> list[str]:
    """Things a reviewer should look at twice. Flags only: the record is left as it is."""
    flags = []
    if run.served_by != run.model:
        flags.append(f"answered by fallback model {run.served_by}, not {run.model}")
    record = run.result
    if record is None:
        return flags + [f"no record: {run.error}"]
    if record.requested_date:
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", record.requested_date):
            flags.append(f"requested_date {record.requested_date!r} is not YYYY-MM-DD")
        elif record.requested_date < mail.received_at.date().isoformat():
            flags.append(f"requested_date {record.requested_date} is before the mail arrived")
    if record.reference and not REFERENCE.match(record.reference.strip().upper()):
        flags.append(f"reference {record.reference!r} is not an SO- or INV- number")
    if record.intent == "not_actionable" and (
        record.po_number or record.reference or record.items or record.requested_date
    ):
        flags.append("not_actionable, but PO, reference, items or date are filled in")
    return flags


def apply_decision(record: TriageResult | None, decision: dict[str, Any]) -> Decision:
    """Turn what the person said into a validated Decision. Raises ValueError on a bad edit."""
    action = decision.get("action")
    note = str(decision.get("note", ""))
    if action == "reject":
        return Decision(action="reject", record=None, note=note)
    if record is None:
        raise ValueError("there is no record to accept or edit; reject it instead")
    if action == "accept":
        return Decision(action="accept", record=record.model_dump(), note=note)
    if action == "edit":
        changes = decision.get("changes") or {}
        unknown = set(changes) - set(TriageResult.model_fields)
        if unknown:
            raise ValueError(f"unknown field(s): {', '.join(sorted(unknown))}")
        edited = TriageResult.model_validate({**record.model_dump(), **changes})
        return Decision(action="edit", record=edited.model_dump(), note=note)
    raise ValueError(f"action must be accept, edit or reject, not {action!r}")


def build_graph(agent, review: bool = False, checkpointer=None):
    """Compile the triage graph. With review=True the graph pauses for a person, which
    needs a checkpointer to hold the paused state (an in-memory one by default).

    agent: TriageAgent, or anything with .triage(mail) -> TriageRun (e.g. SubApiAgent)."""

    def triage(state: TriageState) -> TriageState:
        return {"run": agent.triage(state["mail"])}

    def check(state: TriageState) -> TriageState:
        return {"flags": check_record(state["mail"], state["run"])}

    def ask_person(state: TriageState) -> TriageState:
        run = state["run"]
        answer = interrupt({
            "mail_id": state["mail"].id,
            "record": run.result.model_dump() if run.result else None,
            "error": run.error,
            "flags": state["flags"],
        })
        return {"decision": apply_decision(run.result, answer)}

    graph = StateGraph(TriageState)
    graph.add_node("triage", triage)
    graph.add_node("check", check)
    graph.add_edge(START, "triage")
    graph.add_edge("triage", "check")
    if review:
        graph.add_node("review", ask_person)
        graph.add_edge("check", "review")
        graph.add_edge("review", END)
        return graph.compile(checkpointer=checkpointer or InMemorySaver(), name="triage")
    graph.add_edge("check", END)
    return graph.compile(name="triage")


class TriagePipeline:
    """One mail through the graph, without the review pause. Same shape as TriageAgent
    (.triage(mail) -> TriageRun, plus .model/.effort/.prompt_version), so the eval scores
    the whole flow rather than the bare model call."""

    def __init__(self, agent: TriageAgent) -> None:
        self.agent = agent
        self.graph = build_graph(agent)

    model = property(lambda self: self.agent.model)
    effort = property(lambda self: self.agent.effort)
    prompt_version = property(lambda self: self.agent.prompt_version)
    backend = property(lambda self: getattr(self.agent, "backend", "api"))

    def triage(self, mail: Mail) -> TriageRun:
        state = self.graph.invoke({"mail": mail})
        return replace(state["run"], flags=state["flags"])
