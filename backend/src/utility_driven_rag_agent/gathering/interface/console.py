"""The command line face of a run: its arguments, and the text it prints."""

import argparse
from collections.abc import Sequence
import json

from utility_driven_rag_agent.gathering.application import gathering_service
from utility_driven_rag_agent.gathering.domain import briefs
from utility_driven_rag_agent.gathering.domain import traces


def parse(argv: Sequence[str]) -> argparse.Namespace:
    """Parses the arguments of `make agent`."""
    parser = argparse.ArgumentParser(
        prog="agent",
        description="Runs one trigger and prints an evidence brief.",
    )
    parser.add_argument(
        "trigger", nargs="?", help="Free text, or the id of a message."
    )
    parser.add_argument(
        "--case", help="A case_id from data/mailbox/answer_key.json."
    )
    parser.add_argument("--goal", help="What the brief is for.")
    parser.add_argument(
        "--as-of", help="Tools see only mail sent before this (UTC, ISO)."
    )
    parser.add_argument("--max-steps", type=int, help="Most model calls.")
    parser.add_argument("--time-limit", type=float, help="Most seconds.")
    arguments = parser.parse_args(argv)
    if not arguments.trigger and not arguments.case:
        parser.error("give a trigger (free text or a message id) or --case")
    if arguments.max_steps is not None and arguments.max_steps < 1:
        parser.error("--max-steps must be at least 1")
    return arguments


def _one_line(text: str, width: int) -> str:
    flat = " ".join(text.split())
    return flat if len(flat) <= width else f"{flat[: width - 3]}..."


def _step_line(number: int, step: traces.TraceStep) -> str:
    head = (
        f"{number:>2}  {step.kind.value:<5}  {step.name:<11}  "
        f"{step.latency_seconds:6.2f}s"
    )
    if step.kind is traces.StepKind.MODEL:
        calls = step.result.get("tool_calls", [])
        asked = ", ".join(
            f"{call['tool']}({json.dumps(call['arguments'])})" for call in calls
        )
        text = f"text, {len(step.result.get('text', ''))} chars"
        return (
            f"{head}  in {step.input_tokens:>5}  out {step.output_tokens:>4}"
            f"  -> {_one_line(asked or text, 60)}"
        )
    if "error" in step.result:
        return f"{head}  ERROR {_one_line(str(step.result['error']), 70)}"
    items = step.result.get("results", step.result.get("messages", []))
    size = len(json.dumps(step.result, ensure_ascii=False))
    return (
        f"{head}  {_one_line(json.dumps(step.arguments), 50)}"
        f"  -> {len(items)} items, {size} chars"
    )


def _listed(title: str, entries: list[str]) -> list[str]:
    shown = [f"  - {entry}" for entry in entries] or ["  None."]
    return [title, *shown, ""]


def render_brief(brief: briefs.Brief, run: briefs.RunFacts) -> list[str]:
    """The brief as text, in the layout of docs/problem/05."""
    lines = ["SITUATION", f"  {brief.situation}", "", "EVIDENCE"]
    for number, item in enumerate(brief.evidence, start=1):
        lines += [
            f"  {number}. {item.claim}",
            f"     Why it matters: {item.why_it_matters}",
            f"     Label: {item.label.value} (assigned by the model)",
            f"     Status: {item.status.value}",
            f"     Source: {', '.join(item.message_ids)}",
        ]
    if not brief.evidence:
        lines.append("  None.")
    lines.append("")
    lines += _listed("CONFLICTS", brief.conflicts)
    lines += _listed("GAPS", brief.gaps)
    lines += _listed("STILL UNCERTAIN", brief.uncertain)
    stopped = run.stop_reason.value
    if run.stop_detail:
        stopped += f" ({_one_line(run.stop_detail, 200)})"
    lines += [
        "RUN",
        f"  {len(brief.evidence)} items. {run.model_calls} model calls, "
        f"{run.tool_calls} tool calls, {run.seconds:.1f} s.",
        f"  Stopped: {stopped}.",
    ]
    return lines


def render(result: gathering_service.GatheringResult) -> str:
    """Everything `make agent` prints for one run."""
    trace = result.trace
    run = trace.run
    lines = [
        f"model        {run.model}",
        f"trigger      {_one_line(trace.trigger, 66)}",
        f"as_of        {run.as_of or 'none (whole mailbox)'}",
        f"goal         {_one_line(trace.goal or 'none', 200)}",
        f"limits       {run.max_steps} steps, {run.time_limit_seconds:g} s",
        "",
        "=== trace ===",
    ]
    lines += [
        _step_line(number, step)
        for number, step in enumerate(trace.steps, start=1)
    ]
    lines += [
        "",
        f"stop reason  {run.stop_reason.value}",
        f"model calls  {run.model_calls}",
        f"tool calls   {run.tool_calls}",
        f"tokens       {run.input_tokens} in, {run.output_tokens} out",
        f"wall time    {run.seconds:.1f} s",
        f"as_of check  {len(run.returned_ids)} ids returned by tools, "
        f"{len(run.late_ids)} dated on or after as_of",
        f"dropped      {run.dropped_items} evidence items, cited ids no "
        f"tool returned: {', '.join(run.dropped_ids) or 'none'}",
        f"trace file   {result.trace_path}",
        "",
        "=== evidence brief ===",
        *render_brief(trace.brief, run),
    ]
    return "\n".join(lines)
