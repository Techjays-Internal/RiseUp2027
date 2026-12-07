"""Shared agent instance, memory, and the scripted demo week."""

import logging
import os
import sqlite3
import time
import uuid
from datetime import date

from dotenv import load_dotenv
from langgraph.checkpoint.sqlite import SqliteSaver

from . import graph, trace, whatsapp
from .graph import ELDER_BUTTONS, build, people

load_dotenv()
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
log = logging.getLogger("sukhamano")

# The elder's week (LangGraph checkpointer) and the scheduler's job log both live in this file,
# so they survive a restart. SUKHAMANO_DB lets tests point it at a temp file.
DB_PATH = os.getenv("SUKHAMANO_DB", "sukhamano.db")
_conn = sqlite3.connect(DB_PATH, check_same_thread=False)
agent = build(checkpointer=SqliteSaver(_conn))

LIVE_THREAD = "live"
# Deliberately in memory: a restart routes back to the live thread. The simulation's runner
# thread dies with the process, there is no "/simulate stop", and real elder replies must not
# keep landing in a demo thread for days. The simulated week itself stays in the checkpointer.
_sim_thread = LIVE_THREAD


def today() -> int:
    return date.today().toordinal()


def run(event: dict, thread: str) -> dict:
    """Run the graph for one event and log what it decided (the trace you show on stage)."""
    trace.new_run(event["kind"])
    t0 = time.perf_counter()
    out = agent.invoke({"event": event}, {"configurable": {"thread_id": thread}})
    ms = (time.perf_counter() - t0) * 1000
    log.info("event=%s/%r decision=%s reason=%r latency=%.0fms",
             event["kind"], event["text"], out.get("decision", "-"), out.get("reason", "-"), ms)
    return out


def elder_thread() -> str:
    """Thread the elder's replies go to: the simulated week while one is running, else live."""
    return _sim_thread


def replied_today() -> bool:
    """Has the elder answered anything today (a dose status or a symptom)? Used by the scheduler."""
    state = agent.get_state({"configurable": {"thread_id": elder_thread()}}).values
    record = next((d for d in state.get("history", []) if d["day"] == today()), None)
    return bool(record) and (record["dose"] != "unknown" or bool(record["symptoms"]))


WEEK = [
    ("Mon", [("check_in", ""), ("button", "taken")]),
    ("Tue", [("check_in", ""), ("silence", ""), ("button", "taken")]),
    ("Wed", [("check_in", ""), ("button", "unwell"), ("text", "feeling dizzy since morning")]),
    ("Thu", [("check_in", ""), ("text", "dizzy again, I skipped the BP tablet today")]),
    ("Fri", [("check_in", ""), ("text", "still feel unsteady when I stand up")]),
]


def simulate_week(pause: float = 4.0) -> str:
    """Replay the scripted week on a fresh thread, sending real messages to both phones."""
    global _sim_thread
    _sim_thread = f"sim-{uuid.uuid4().hex[:8]}"  # unique per run (D-051)
    p = people()
    log.info("=== simulate week on thread %s (elder %s, family %s) ===", _sim_thread, p["elder"], p["family"])
    for day_no, (label, events) in enumerate(WEEK, start=1):
        log.info("--- %s ---", label)
        # Show the simulated day and Amma's scripted reply in the chat itself, so a demo
        # recording of the phone shows what the agent is reacting to (D-031).
        whatsapp.send(p["elder_phone"], f"📅 *{DAY_NAMES[label]}* (simulated day {day_no})")
        for kind, text in events:
            echo = scripted_echo(kind, text, p["elder"])
            if echo:
                log.info("%s (scripted): %s", p["elder"], echo)
                whatsapp.send(p["elder_phone"], echo)
                time.sleep(pause / 4)
            run({"kind": kind, "text": text, "day": day_no}, _sim_thread)
            time.sleep(pause)
    whatsapp.send(p["elder_phone"], "✅ End of simulated week. Tap a button above to answer as family.")
    return _sim_thread


# What Paresh does in the family-view week, after Amma's events of that day.
FAMILY_STEPS = {
    "Wed": [("this week", "💬 _{family} asked:_ “this week”")],
    "Fri": [("approve_doctor", "👆 _{family} tapped:_ *Book doctor*")],
}


def simulate_family(pause: float = 4.0) -> str:
    """The same week from the family's side (D-032): Amma's messages are muted, Paresh sees
    the alerts, an evening summary each day, a midweek "this week" and the doctor approval."""
    global _sim_thread
    _sim_thread = f"sim-family-{uuid.uuid4().hex[:8]}"
    p = people()
    to = p["family_phone"]
    log.info("=== simulate family view on thread %s (family %s) ===", _sim_thread, p["family"])
    whatsapp.send(to, f"👨‍👩‍👦 *Family view*: what {p['family']} sees while Sukhamano looks after {p['elder']} this week.")
    graph.MUTED_ROLES.add("elder")
    try:
        for day_no, (label, events) in enumerate(WEEK, start=1):
            log.info("--- %s (family view) ---", label)
            whatsapp.send(to, f"📅 *{DAY_NAMES[label]}* (simulated day {day_no})")
            for kind, text in events:
                run({"kind": kind, "text": text, "day": day_no}, _sim_thread)
            time.sleep(pause)
            for command, echo in FAMILY_STEPS.get(label, []):
                line = echo.format(family=p["family"])
                log.info("%s (scripted): %s", p["family"], line)
                whatsapp.send(to, line)
                time.sleep(pause / 4)
                run({"kind": "family_reply", "text": command, "day": day_no}, _sim_thread)
                time.sleep(pause)
            run({"kind": "evening", "text": "", "day": day_no}, _sim_thread)
            time.sleep(pause)
    finally:
        graph.MUTED_ROLES.discard("elder")
    whatsapp.send(to, "✅ End of simulated week (family view).")
    return _sim_thread


DAY_NAMES = {"Mon": "Monday", "Tue": "Tuesday", "Wed": "Wednesday", "Thu": "Thursday", "Fri": "Friday"}


def scripted_echo(kind: str, text: str, elder: str) -> str | None:
    """The chat line that shows what the simulated elder did, or None for the agent's own check-in."""
    if kind == "button":
        title = dict(ELDER_BUTTONS).get(text, text)
        return f"👆 _{elder} tapped:_ *{title}*"
    if kind == "text":
        return f"💬 _{elder} replied:_ “{text}”"
    if kind == "silence":
        return f"⏳ _No reply from {elder} for an hour…_"
    return None
