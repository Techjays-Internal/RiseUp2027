"""The Context-Aware DevOps Agent — a LangGraph state machine with a real
human-in-the-loop cycle: it scans the repo once (deterministic), then visits
each non-PRESENT finding one at a time, asks the human what to do, and loops
back to itself until every finding has been handled.

    START -> scan -> process_one -> (more findings?) -> process_one (self-loop)
                                  -> (done) -> summary -> END
"""

from pathlib import Path
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

import fixes
from checks import Check, run_all
from llm import draft_fix, explain_check


class DevOpsState(TypedDict, total=False):
    root: Path
    checks: list[Check]
    idx: int
    log: list[dict]
    quit: bool
    input_fn: object  # callable(prompt: str) -> str — swappable for tests


def scan(state: DevOpsState) -> DevOpsState:
    checks = run_all(state["root"])
    return {**state, "checks": checks, "idx": 0, "log": []}


def route_after_scan(state: DevOpsState) -> str:
    return "process_one" if state["checks"] else "summary"


def _ask(state: DevOpsState, prompt: str) -> str:
    input_fn = state.get("input_fn", input)
    return input_fn(prompt).strip().lower()


def process_one(state: DevOpsState) -> DevOpsState:
    idx = state["idx"]
    check = state["checks"][idx]
    log = list(state["log"])

    if check.status == "PRESENT":
        print(f"  [ok] {check.label}")
        return {**state, "idx": idx + 1, "log": log}

    print(f"\n[{check.status}] {check.label}")
    print(f"  evidence: {check.evidence}")

    answer = _ask(state, "  fix now / explain / skip / quit? [f/e/s/q] ")

    if answer == "q":
        return {**state, "idx": len(state["checks"]), "quit": True, "log": log}

    if answer == "e":
        print(f"  -> {explain_check(check)}")
        answer = _ask(state, "  fix now / skip? [f/s] ")

    if answer == "f":
        if check.auto_fixable:
            try:
                result = fixes.apply(check.id, state["root"])
                print(f"  done: {result}")
                log.append({"check": check.id, "action": "applied", "detail": result})
            except Exception as exc:
                print(f"  could not apply automatically: {exc}")
                log.append({"check": check.id, "action": "failed", "detail": str(exc)})
        else:
            draft = draft_fix(check)
            print(f"\n  suggested fix (not applied automatically — review and apply yourself):\n")
            print("  " + draft.replace("\n", "\n  "))
            log.append({"check": check.id, "action": "drafted", "detail": draft})
    else:
        print("  skipped.")
        log.append({"check": check.id, "action": "skipped"})

    return {**state, "idx": idx + 1, "log": log}


def route_after_process(state: DevOpsState) -> str:
    if state.get("quit") or state["idx"] >= len(state["checks"]):
        return "summary"
    return "process_one"


def summary(state: DevOpsState) -> DevOpsState:
    print("\n=== DevOps agent summary ===")
    if not state["log"]:
        print("  Everything checked was already PRESENT.")
    for entry in state["log"]:
        print(f"  {entry['check']}: {entry['action']}")
    return state


def build_graph():
    graph = StateGraph(DevOpsState)
    graph.add_node("scan", scan)
    graph.add_node("process_one", process_one)
    graph.add_node("summary", summary)

    graph.add_edge(START, "scan")
    graph.add_conditional_edges("scan", route_after_scan, {"process_one": "process_one", "summary": "summary"})
    graph.add_conditional_edges(
        "process_one", route_after_process, {"process_one": "process_one", "summary": "summary"}
    )
    graph.add_edge("summary", END)
    return graph.compile()


def run(root: Path, input_fn=None) -> DevOpsState:
    app = build_graph()
    initial: DevOpsState = {"root": root}
    if input_fn is not None:
        initial["input_fn"] = input_fn
    return app.invoke(initial, config={"recursion_limit": 100})
