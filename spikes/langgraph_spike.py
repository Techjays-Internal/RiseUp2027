"""Framework spike (Week 1 Thursday): LangGraph features RunDoctor depends on.

1. An explicit flow with a conditional edge (diagnose -> retrieve evidence only if confidence low).
2. interrupt() + resume, which the "ask the operator" step needs.
3. graph.stream() of node updates, which the live investigation view needs.
No LLM here on purpose: this checks the control flow, not the model.

Usage:  python -m spikes.langgraph_spike
"""

from typing import TypedDict

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt


class State(TypedDict, total=False):
    confidence: float
    answer: str


def diagnose(state: State) -> State:
    return {"confidence": 0.4}


def ask_operator(state: State) -> State:
    reply = interrupt({"ask": "Upload the screenshot for step 2", "input": "file"})
    return {"answer": f"operator said: {reply}", "confidence": 0.9}


graph = StateGraph(State)
graph.add_node("diagnose", diagnose)
graph.add_node("ask_operator", ask_operator)
graph.add_edge(START, "diagnose")
graph.add_conditional_edges("diagnose", lambda s: "ask_operator" if s["confidence"] < 0.8 else END)
graph.add_edge("ask_operator", END)
app = graph.compile(checkpointer=MemorySaver())

if __name__ == "__main__":
    cfg = {"configurable": {"thread_id": "spike-1"}}
    for update in app.stream({}, cfg, stream_mode="updates"):
        print("update:", update)            # paused: shows the __interrupt__ payload
    for update in app.stream(Command(resume="step_02.png"), cfg, stream_mode="updates"):
        print("resumed:", update)
    print("final state:", app.get_state(cfg).values)
