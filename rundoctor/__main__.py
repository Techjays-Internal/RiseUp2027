"""CLI: python -m rundoctor RUN-0007 [--json | --quiet]
     python -m rundoctor --files steps.csv step_02.png ...   (any mix of .json .csv .log .txt
                                                             .png .jpg .zip, via the log adapter)

Default: a structured, readable investigation (input -> stage 1 logs -> stage 2 screenshots ->
operator -> result), then where the trace was saved.
--json:  the same, plus the full validated diagnosis JSON at the end.
--quiet: only the diagnosis JSON (for scripts).
"""

import argparse
import json
import sys
import textwrap

from pathlib import Path

from . import adapter
from .agent import AgentError, diagnose_run
from .config import CONFIDENCE_OK, MIN_CONFIDENCE, ROOT, UPLOADS_DIR

LINE = "─" * 72


def wrap(text: str, indent: int, width: int = 100) -> str:
    pad = " " * indent
    return textwrap.fill(str(text), width=width, initial_indent=pad, subsequent_indent=pad)


def bar(conf: float) -> str:
    n = round(conf * 20)
    return "█" * n + "·" * (20 - n)


class Report:
    """Turns the agent's live events into a sectioned, readable investigation."""

    SECTIONS = {
        "adapt_input": "INPUT · what the run contains",
        "investigate": "STAGE 1 · LOGS ONLY · the agent reads the step log",
        "retrieve_evidence": "STAGE 2 · SCREENSHOT EVIDENCE · OCR of the stored screenshots",
        "ask_operator": "ASK THE OPERATOR · evidence the run can't provide",
    }

    def __init__(self, run_id: str):
        self.run_id = run_id
        self.section = None
        self.n = 0                # section counter
        self.step = 0             # numbered agent decisions inside Stage 1
        self.last = None          # last diagnosis event, to explain the routing decision
        self.tokens = 0
        self.llm_calls = 0
        self.cost = 0.0

    def header(self, title: str) -> None:
        self.n += 1
        print(f"\n[{self.n}] {title}\n{LINE}")

    def decision(self, next_node: str) -> None:
        """After a diagnosis, say which way the graph went and why."""
        d, self.last = self.last, None
        if d is None:
            return
        c = d["confidence"]
        if next_node == "retrieve_evidence":
            why = f"confidence {c:.2f} is below {CONFIDENCE_OK:.2f} -> fetch the screenshots it asked for"
        elif next_node == "ask_operator":
            why = f"confidence {c:.2f} is below {CONFIDENCE_OK:.2f} and no useful screenshot is left -> ask the operator"
        elif c >= CONFIDENCE_OK:
            why = f"confidence {c:.2f} is at least {CONFIDENCE_OK:.2f} -> answer"
        elif c < MIN_CONFIDENCE:
            why = f"confidence {c:.2f} is below {MIN_CONFIDENCE:.2f} -> answer INSUFFICIENT_EVIDENCE"
        else:
            why = f"nothing more to fetch -> answer with confidence {c:.2f}"
        print(f"\n    DECISION: {why}")

    def __call__(self, e: dict) -> None:
        kind = e["type"]
        if kind == "node":
            node = e["node"]
            self.decision(node)
            if node in self.SECTIONS and self.section != node:
                self.section = node
                self.header(self.SECTIONS[node])
            elif node == "rediagnose" and self.section != "retrieve_evidence":
                self.section = node
                self.header("RE-DIAGNOSE · with the operator's answer")
        elif kind == "adapter":
            where = "uploads" if (UPLOADS_DIR / self.run_id).is_dir() else "data/runs"
            print(f"    Run:   {self.run_id}  (folder {where}/{self.run_id}/)")
            print(f"    Found: {e['summary']}")
        elif kind == "llm_call":
            self.llm_calls += 1
            self.tokens += e["input_tokens"] + e["output_tokens"]
            self.cost += e.get("est_cost_usd", 0)
            if e["node"] == "investigate":
                self.step += 1
                print(f"\n    {self.step}. Agent thinks: ")
                print(wrap(e["reason"] or e["parse_error"], 7))
        elif kind == "tool_call":
            args = ", ".join(str(v) for v in e["args"].values())
            print(f"       Reads:  {e['tool']}({args})   [{e['latency_s']}s]")
            print(wrap("Found:  " + e.get("brief", e["result_summary"]), 7))
        elif kind == "diagnosis":
            if e["node"] != "diagnose":
                title = "RE-DIAGNOSIS (with the new evidence)"
            elif e.get("stage") == "confirmed":
                title = "FIRST DIAGNOSIS (logs + the uploaded screenshot)"
            else:
                title = "PRELIMINARY DIAGNOSIS (logs only)"
            print(f"\n    {title}")
            print(f"       Best answer: {e['category']}, failing step {e['failing_step']}, "
                  f"confidence {e['confidence']:.2f}")
            print("       Hypotheses:")
            for h in e["hypotheses"]:
                print(f"         {bar(h['confidence'])} {h['confidence']:.2f}  {h['cause'][:60]}")
            print(wrap("Why: " + (e.get("reason") or ""), 7))
            self.last = e
        elif kind == "retry":
            print(f"       RETRY: {e['target']} attempt {e['attempt']} failed ({e['error'][:70]}); "
                  f"waiting {e['wait_s']}s")
        elif kind == "guard":
            detail = {"repeat_call": f"{e.get('call')} already made; not run again",
                      "loop_break": f"{e.get('call')} asked for again; investigation stopped",
                      "error_streak": f"{e.get('errors_in_a_row')} tool errors in a row; "
                                      "investigation stopped",
                      "budget_stop": f"{e.get('reason')}; stopping cleanly"}.get(e["guard"], "")
            print(f"    GUARD: {e['guard']}" + (f" ({detail})" if detail else ""))
        elif kind == "questions":
            for q in e["questions"]:
                print(f"    ? {q['ask']}  ({q['input']})")
                print(wrap("why: " + q["why"], 6))
            if not e.get("answered"):
                print("    (command line: nobody can answer here, so the questions go into the result)")


def show_result(d: dict, n: int) -> None:
    print(f"\n[{n}] RESULT\n{'═' * 72}")
    stage = "CONFIRMED (screenshot evidence was read)" if d["stage"] == "confirmed" \
        else "PRELIMINARY (from the logs only)"
    step = d["failing_step"] if d["failing_step"] is not None else "unknown"
    print(f"    Category:      {d['category']}")
    print(f"    Failing step:  {step}")
    print(f"    Confidence:    {d['confidence']:.2f}  {stage}")
    print("\n    Root cause:")
    print(wrap(d["root_cause"], 7))
    print("\n    Evidence used:")
    for item in d["evidence"]:
        print(wrap("- " + item, 7).replace("       - ", "     - ", 1))
    print("\n    Fix now:")
    print(wrap(d["fix"], 7))
    print("\n    Prevention:")
    print(wrap(d["prevention"], 7))
    print("\n    Start logging:")
    print(wrap(d["log_gap"], 7))
    if d["questions"]:
        print("\n    Open questions for the operator:")
        for q in d["questions"]:
            print(wrap("- " + q["ask"], 7))


def files_to_run(paths: list[str], quiet: bool) -> str | None:
    """Read the files through the log adapter and save them as an upload run (RUN-8NNN)."""
    files = []
    for p in map(Path, paths):
        if not p.is_file():
            print(f"Error: {p} is not a file.", file=sys.stderr)
            return None
        files.append((p.name, p.read_bytes()))
    a = adapter.adapt(files)
    if not quiet:
        print(f"Log adapter: {a.summary()}")
        for s in a.skipped:
            print(f"  skipped {s}")
    if not a.usable:
        print("Error: none of the files could be used. Accepted: a step log (.json, .csv, .log, "
              ".txt), screenshots (.png, .jpg) or a .zip of a run folder.", file=sys.stderr)
        return None
    try:
        run_id = adapter.save_as_run(a)
    except OSError as e:
        print(f"Error: could not save the upload ({e}).", file=sys.stderr)
        return None
    if not quiet:
        print(f"Saved as {run_id} (uploads/{run_id}/)\n")
    return run_id


def main() -> int:
    parser = argparse.ArgumentParser(description="Diagnose a failed bot run.")
    parser.add_argument("run_id", nargs="?", help="a stored run, e.g. RUN-0007")
    parser.add_argument("--files", nargs="+", metavar="FILE",
                        help="diagnose these files instead (.json .csv .log .txt .png .jpg .zip)")
    parser.add_argument("--json", action="store_true", help="also print the full diagnosis JSON")
    parser.add_argument("--quiet", action="store_true", help="print only the diagnosis JSON")
    args = parser.parse_args()
    if bool(args.run_id) == bool(args.files):
        parser.error("give either a run ID or --files")
    if args.files:
        args.run_id = files_to_run(args.files, quiet=args.quiet)
        if not args.run_id:
            return 2

    report = None if args.quiet else Report(args.run_id)
    if report:
        print(f"RunDoctor · investigating {args.run_id}")
    try:
        diagnosis, trace_path = diagnose_run(args.run_id, on_event=report)
    except AgentError as e:
        print(f"Error: {e}", file=sys.stderr)
        if e.trace_path:
            print(f"trace: {e.trace_path.relative_to(ROOT)}", file=sys.stderr)
        return 2

    d = diagnosis.model_dump()
    if args.quiet:
        print(json.dumps(d, indent=2))
        return 0
    report.decision("output")
    show_result(d, report.n + 1)
    print(f"\n{LINE}\n    {report.llm_calls} model calls, {report.tokens:,} tokens, ~${report.cost:.4f} est."
          f" · full trace: {trace_path.relative_to(ROOT)}")
    if args.json:
        print("\nFULL DIAGNOSIS (JSON)")
        print(json.dumps(d, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
