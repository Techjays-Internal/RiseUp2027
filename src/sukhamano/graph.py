"""The Sukhamano agent as a LangGraph graph.

One graph run per event. The checkpointer keeps each elder's week (thread_id = elder),
which is the agent's memory across days.

    event ─┬─ check_in ──────────────────────────────> checkin ──> END
           ├─ family_reply ──────────────────────────> family  ──> END
           ├─ evening ───────────────────────────────> evening ──> END
           ├─ family_question ─> qa_start ─> qa_model ⇄ qa_tools ─> qa_reply ──> END
           └─ button / text / silence ─> understand ─> decide ─> act ──> END

Escalation (understand → decide → act) is rules; the model only reads text. The family Q&A is
where the model chooses tools (tools.py), capped at MAX_QA_STEPS model calls (D-043).
"""

import os
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

from . import llm, tools, trace, whatsapp
from .extract import extract, keyword_extract
from .ladder import RED_FLAGS, DayRecord, day_label, decide, symptom_days


class Event(TypedDict):
    kind: str  # check_in | button | text | silence | family_reply | evening | family_question
    text: str
    day: int


class State(TypedDict, total=False):
    event: Event
    history: list[DayRecord]
    alerted: list[str]
    doctor_suggested: bool
    extracted: dict[str, Any]
    decision: str
    reason: str
    sent: list[dict]
    qa_messages: list[dict]
    qa_steps: int


def people() -> dict:
    return {
        "elder": os.getenv("ELDER_NAME", "Amma"),
        "elder_phone": os.getenv("ELDER_PHONE", "elder"),
        "family": os.getenv("FAMILY_NAME", "Paresh"),
        "family_phone": os.getenv("FAMILY_PHONE", "family"),
    }


ELDER_BUTTONS = [("taken", "Taken"), ("not_yet", "Not yet"), ("unwell", "Feeling unwell")]


# Roles whose messages are recorded but not sent; the family-view simulation mutes "elder" (D-032).
MUTED_ROLES: set[str] = set()


def _send(sent: list[dict], role: str, text: str, buttons=None) -> None:
    """Send to the elder or the family (role), resolved to a phone number at send time."""
    to = people()[f"{role}_phone"]
    if role not in MUTED_ROLES:
        whatsapp.send(to, text, buttons)
    sent.append({"to": to, "role": role, "text": text, "buttons": [t for _, t in buttons] if buttons else []})


# ---- nodes -------------------------------------------------------------------

def route(state: State) -> str:
    kind = state["event"]["kind"]
    if kind == "check_in":
        return "checkin"
    if kind == "family_reply":
        return "family"
    if kind == "evening":
        return "evening"
    if kind == "family_question":
        return "qa_start"
    return "understand"


def checkin(state: State) -> State:
    p, sent = people(), []
    _send(sent, "elder",
          f"Good morning {p['elder']} 🌼 Sukham? Have you taken your morning medicine?",
          ELDER_BUTTONS)
    return {"sent": sent, "decision": "check_in", "reason": "Morning check-in sent"}


def understand(state: State) -> State:
    ev = state["event"]
    facts = extract(ev["kind"], ev["text"])
    # Guardrail: red-flag words are caught by plain keywords too, never only by the LLM.
    if ev["kind"] == "text":
        red = set(keyword_extract(ev["text"])["symptoms"]) & RED_FLAGS
        facts["symptoms"] = sorted(set(facts["symptoms"]) | red)

    history = [dict(d) for d in state.get("history", [])]
    today = next((d for d in history if d["day"] == ev["day"]), None)
    if today is None:
        today = {"day": ev["day"], "dose": "unknown", "symptoms": []}
        history.append(today)
    if facts["dose"] != "unknown":
        today["dose"] = facts["dose"]
    today["symptoms"] = sorted(set(today["symptoms"]) | set(facts["symptoms"]))
    return {"history": history, "extracted": facts}


def decide_node(state: State) -> State:
    ev = state["event"]
    today = next(d for d in state["history"] if d["day"] == ev["day"])
    if state["extracted"].get("unwell") and not today["symptoms"]:
        return {"decision": "follow_up", "reason": "Feeling unwell; asking what is wrong"}
    if state["extracted"].get("unclear") and today["dose"] == "unknown" and not today["symptoms"]:
        return {"decision": "follow_up", "reason": "Reply not understood; asking for more"}  # D-050
    decision, reason = decide(
        state["history"], ev["day"], silent=ev["kind"] == "silence",
        alerted=state.get("alerted", []), doctor_suggested=state.get("doctor_suggested", False),
    )
    return {"decision": decision, "reason": reason}


def act(state: State) -> State:
    p, sent = people(), []
    decision, reason, ev = state["decision"], state["reason"], state["event"]
    today = next(d for d in state["history"] if d["day"] == ev["day"])
    elder, fam = p["elder"], p["family"]
    update: State = {}

    if decision == "urgent":
        _send(sent, "family",
              f"⚠️ URGENT: {elder} just said: “{ev['text']}”. {reason}. Please call {elder} now.")
        _send(sent, "elder",
              f"{elder}, I have told {fam} right away. Please sit down and stay where you are. "
              "If it is severe, call 108 now.")
    elif decision == "suggest_doctor":
        _send(sent, "family",
              f"🩺 {elder} says the {', '.join(today['symptoms'])} is still there after my earlier alert. "
              "I suggest a doctor visit. Shall I go ahead?",
              [("approve_doctor", "Book doctor"), ("family_handle", "I'll handle it")])
        _send(sent, "elder",
              f"Thank you {elder}. I have asked {fam} about seeing a doctor. Please rest today 🙏")
        update["doctor_suggested"] = True
    elif decision == "alert_family":
        _send(sent, "family",
              f"🔔 Heads up about {elder}: {reason}. Worth a call today.")
        _send(sent, "elder",
              f"Thank you for telling me, {elder}. I have let {fam} know so they can call you.")
        update["alerted"] = sorted(set(state.get("alerted", [])) | set(today["symptoms"]))
    elif decision == "follow_up":
        if ev["kind"] == "silence":
            text = f"{elder}, just checking again 🙂 Did you take your medicine?"
            _send(sent, "elder", text, ELDER_BUTTONS)
        elif state["extracted"].get("unwell") and not today["symptoms"]:
            _send(sent, "elder", f"I'm sorry, {elder}. What is troubling you? Type a few words.")
        elif state["extracted"].get("unclear") and not today["symptoms"] and today["dose"] == "unknown":
            _send(sent, "elder", f"Thank you, {elder} 🙏 I didn't quite follow. How are you feeling, "
                                 "and have you taken your medicine?", ELDER_BUTTONS)
        elif today["symptoms"]:
            _send(sent, "elder",
                  f"I've noted that, {elder}. Please rest and drink water. I'll check on you again tomorrow.")
        else:
            _send(sent, "elder", f"No problem, {elder}. I'll remind you again in an hour 🙂")
    else:
        _send(sent, "elder", f"Wonderful, {elder}! Have a lovely day 🌼")

    update["sent"] = sent
    return update


def family(state: State) -> State:
    p, sent = people(), []
    choice = state["event"]["text"]
    if choice == "approve_doctor":
        _send(sent, "family",
              f"Done ✅ I'll share {p['elder']}'s week summary for the doctor. (Booking is a demo stub.)")
    elif choice == "family_handle":
        _send(sent, "family", f"Okay 👍 I'll keep checking in on {p['elder']} as usual.")
    else:
        week = sorted(state.get("history", []), key=lambda d: d["day"])[-7:]
        lines = [f"{day_label(d['day'])}: {DOSE_TEXT[d['dose']]}, "
                 f"{', '.join(d['symptoms']) or 'no symptoms'}" for d in week]
        _send(sent, "family", f"📋 {p['elder']}'s week:\n" + ("\n".join(lines) or "No check-ins yet."))
    return {"sent": sent, "decision": f"family_{choice.replace(' ', '_')}", "reason": "Family request"}


DOSE_TEXT = {"taken": "✅ medicine taken", "missed": "❌ medicine missed", "unknown": "❔ no answer about medicine"}


def evening(state: State) -> State:
    """Evening summary for the family: how today went, and any symptom that is repeating."""
    p, sent, today = people(), [], state["event"]["day"]
    history = state.get("history", [])
    record = next((d for d in history if d["day"] == today), None)
    if record is None:
        text = f"🌙 {p['elder']} today: no reply to any check-in. You may want to call."
    else:
        parts = [DOSE_TEXT[record["dose"]]]
        for s in record["symptoms"]:
            days = symptom_days(history, today, s)
            parts.append(f"{s} (day {len(days)} this week)" if len(days) > 1 else f"{s} (new today)")
        if not record["symptoms"]:
            parts.append("no symptoms")
        text = f"🌙 {p['elder']} today: " + ", ".join(parts) + "."
    _send(sent, "family", text)
    return {"sent": sent, "decision": "evening_summary", "reason": text}


# ---- family Q&A: the model chooses tools -----------------------------------------

MAX_QA_STEPS = 4
QA_SYSTEM = (
    "You answer a family member's question about {elder}'s medicine and symptoms this week. "
    "Look facts up with the tools; never guess or invent. Never give medical advice or suggest "
    "changing a dose. Answer in one to three short sentences."
)


def qa_start(state: State) -> State:
    question = state["event"]["text"]
    return {"qa_steps": 0, "qa_messages": [
        {"role": "system", "content": QA_SYSTEM.format(elder=people()["elder"])},
        {"role": "user", "content": question}]}


def qa_model(state: State) -> State:
    message = llm.chat(state["qa_messages"], tools=tools.SPECS, purpose="family_qa_graph")
    turn = {"role": "assistant", "content": message.get("content") or ""}
    if message.get("tool_calls"):
        turn["tool_calls"] = message["tool_calls"]
    return {"qa_messages": state["qa_messages"] + [turn], "qa_steps": state["qa_steps"] + 1}


def qa_route(state: State) -> str:
    last = state["qa_messages"][-1]
    if last.get("tool_calls") and state["qa_steps"] < MAX_QA_STEPS:
        return "qa_tools"
    return "qa_reply"


def qa_tools(state: State) -> State:
    results = [{"role": "tool", "tool_call_id": call["id"],
                "content": tools.run(call["function"]["name"], call["function"].get("arguments") or "{}",
                                     state, state["event"]["day"])}
               for call in state["qa_messages"][-1]["tool_calls"]]
    return {"qa_messages": state["qa_messages"] + results}


def qa_reply(state: State) -> State:
    last = state["qa_messages"][-1]
    text = last.get("content") if not last.get("tool_calls") else ""
    if not text:
        text = f"Sorry, I couldn't work that out. Type \"this week\" for {people()['elder']}'s week."
    sent: list[dict] = []
    _send(sent, "family", f"💬 {text}")
    return {"sent": sent, "decision": "family_answer", "reason": f"{state['qa_steps']} model call(s)"}


def build(checkpointer=None):
    g = StateGraph(State)
    nodes = {"checkin": checkin, "understand": understand, "decide": decide_node, "act": act,
             "family": family, "evening": evening, "qa_start": qa_start, "qa_model": qa_model,
             "qa_tools": qa_tools, "qa_reply": qa_reply}
    for name, fn in nodes.items():
        g.add_node(name, trace.traced_node(name, fn))
    g.add_conditional_edges(START, route, ["checkin", "understand", "family", "evening", "qa_start"])
    g.add_edge("evening", END)
    g.add_edge("qa_start", "qa_model")
    g.add_conditional_edges("qa_model", qa_route, ["qa_tools", "qa_reply"])
    g.add_edge("qa_tools", "qa_model")
    g.add_edge("qa_reply", END)
    g.add_edge("understand", "decide")
    g.add_edge("decide", "act")
    g.add_edge("act", END)
    g.add_edge("checkin", END)
    g.add_edge("family", END)
    return g.compile(checkpointer=checkpointer)
