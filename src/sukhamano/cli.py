"""Command line for trying the agent without WhatsApp (D-045). Nothing is ever sent from here.

  python -m sukhamano ask [--llm] "dizzy" "dizzy again, skipped it"   one message per day, prints decisions
  python -m sukhamano eval [--llm] [--set regression]                  golden set, pass/fail per case + rate
                                                                       (--llm: the model reads the text)
  python -m sukhamano qa "did she take her tablet on Thursday?"        family Q&A, LangGraph tool loop
  python -m sukhamano raw "did she take her tablet on Thursday?"       same question, hand-written loop
  python -m sukhamano week [pause]                                     replay the scripted demo week (printed)
"""

import argparse
import json
import os
import sys
from pathlib import Path

from langgraph.checkpoint.memory import MemorySaver

from . import graph, raw_loop, trace

EVALS = Path(__file__).resolve().parents[2] / "evals"
GOLDEN = EVALS / "golden.json"


def _agent():
    graph.MUTED_ROLES.update({"elder", "family"})  # the CLI never sends WhatsApp messages
    return graph.build(checkpointer=MemorySaver())


def _run(agent, thread: str, kind: str, text: str, day: int) -> dict:
    trace.new_run(kind)
    return agent.invoke({"event": {"kind": kind, "text": text, "day": day}},
                        {"configurable": {"thread_id": thread}})


def _reader(use_llm: bool) -> str:
    """Keywords (fast, deterministic) unless --llm, which makes the model read every typed reply."""
    from . import llm

    if use_llm:
        os.environ["SUKHAMANO_READER"] = "llm"
        return "model"
    os.environ.pop("LLM_BASE_URL", None)
    os.environ.pop("SUKHAMANO_READER", None)
    return "keywords"


def ask(messages: list[str], first_day: int, use_llm: bool = False) -> None:
    print(f"reader: {_reader(use_llm)}")
    agent = _agent()
    for i, text in enumerate(messages):
        out = _run(agent, "cli", "text", text, first_day + i)
        print(f"\n{graph.day_label(first_day + i)}  Amma: {text}")
        print(f"     decision: {out['decision']}  ({out['reason']})")
        for m in out["sent"]:
            print(f"     -> {m['role']}: {m['text']}")


def evaluate(use_llm: bool, report: Path | None = None, case_set: str = "golden") -> int:
    from . import llm

    llm.USED.clear()
    reader = _reader(use_llm)
    cases = json.loads((EVALS / f"{case_set}.json").read_text())["cases"]
    passed, results = 0, []
    print(f"{'case':28} {'expected':15} {'got':15} result")
    for case in cases:
        agent = _agent()
        out = {}
        for day, kind, text in case["messages"]:
            out = _run(agent, case["id"], kind, text, day)
        ok = out["decision"] == case["expect"] and case.get("reason_contains", "") in out["reason"]
        passed += ok
        results.append({"id": case["id"], "expected": case["expect"], "got": out["decision"],
                        "reason": out["reason"], "passed": ok})
        trace.write("eval", case["id"], expected=case["expect"], got=out["decision"], passed=ok)
        print(f"{case['id']:28} {case['expect']:15} {out['decision']:15} {'PASS' if ok else 'FAIL  ' + out['reason']}")
    rate = passed / len(cases)
    if llm.USED:
        reader += " via " + ", ".join(f"{name} ({n} calls)" for name, n in llm.USED.items())
    print(f"\n{passed}/{len(cases)} passed ({rate:.0%}) · set: {case_set} · reader: {reader}")
    if report:
        from datetime import datetime, timezone

        report.write_text(json.dumps({"run_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "set": case_set,
                                      "reader": reader, "passed": passed, "total": len(cases),
                                      "rate": round(rate, 3), "cases": results}, indent=2) + "\n")
        print(f"report: {report}")
    return 0 if passed == len(cases) else 1


def _demo_state() -> dict:
    """A fresh agent that has lived through the scripted demo week, for Q&A."""
    from .runtime import WEEK

    agent = _agent()
    saved = os.environ.pop("LLM_BASE_URL", None)  # replay the week with the fast keyword reader
    try:
        for day, (_label, events) in enumerate(WEEK, start=1):
            for kind, text in events:
                _run(agent, "qa", kind, text, day)
    finally:
        if saved:
            os.environ["LLM_BASE_URL"] = saved
    return {"agent": agent, "state": agent.get_state({"configurable": {"thread_id": "qa"}}).values}


def qa(question: str, raw: bool) -> int:
    from . import llm

    if not llm.available():
        print("Family Q&A needs the model: start SubAPI and set LLM_BASE_URL, or install and sign in "
              "to Claude Code (see README).")
        return 2
    fallback = " (falls back to the claude command if SubAPI is down)" if llm.backend() == "subapi" else ""
    print(f"model backend: {llm.backend()}{fallback}")
    demo = _demo_state()
    if raw:
        trace.new_run("raw_loop")
        answer, steps = raw_loop.answer(question, demo["state"], today=5)
        print(f"\n[raw loop] {steps} model call(s)\n{answer}")
    else:
        out = _run(demo["agent"], "qa", "family_question", question, 5)
        print(f"\n[LangGraph] {out['reason']}\n{out['sent'][0]['text']}")
    print(f"\ntrace: {os.getenv('SUKHAMANO_TRACE_FILE', 'traces/trace.jsonl')}")
    return 0


def main(argv: list[str]) -> int:
    from dotenv import load_dotenv

    load_dotenv()
    os.environ["WHATSAPP_TOKEN"] = ""  # never send from the command line; "" survives later load_dotenv() calls (D-051)
    if not argv or argv[0].replace(".", "", 1).isdigit():  # old form: python -m sukhamano [pause]
        argv = ["week", *argv]
    parser = argparse.ArgumentParser(prog="python -m sukhamano", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="cmd", required=True)
    p_ask = sub.add_parser("ask", help="one elder message per day; prints the decisions")
    p_ask.add_argument("messages", nargs="+")
    p_ask.add_argument("--day", type=int, default=1, help="day of the first message (1 = Mon)")
    p_ask.add_argument("--llm", action="store_true", help="the model reads the text instead of keywords")
    p_eval = sub.add_parser("eval", help="run the golden set")
    p_eval.add_argument("--llm", action="store_true", help="read text with the model instead of keywords")
    p_eval.add_argument("--report", type=Path, help="also write the per-case results as JSON here")
    p_eval.add_argument("--set", dest="case_set", choices=["golden", "regression"], default="golden",
                        help="golden (15 cases, the default) or regression (more behaviours)")
    for name in ("qa", "raw"):
        p = sub.add_parser(name, help=f"family question ({'hand-written loop' if name == 'raw' else 'LangGraph'})")
        p.add_argument("question")
    p_week = sub.add_parser("week", help="replay the scripted demo week (printed, never sent)")
    p_week.add_argument("pause", nargs="?", type=float, default=0.5)
    args = parser.parse_args(argv)

    if args.cmd == "ask":
        ask(args.messages, args.day, args.llm)
        return 0
    if args.cmd == "eval":
        return evaluate(args.llm, args.report, args.case_set)
    if args.cmd in ("qa", "raw"):
        return qa(args.question, raw=args.cmd == "raw")
    from .runtime import simulate_week

    simulate_week(pause=args.pause)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
