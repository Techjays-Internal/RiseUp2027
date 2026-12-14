"""The command line face of a run: its arguments, and the text it prints."""

import argparse
from collections.abc import Sequence
import json

from utility_driven_rag_agent.gathering.application import gathering_service
from utility_driven_rag_agent.gathering.domain import arms
from utility_driven_rag_agent.gathering.domain import briefs
from utility_driven_rag_agent.gathering.domain import control
from utility_driven_rag_agent.gathering.domain import retrieval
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
        "--case",
        help=(
            "A development case_id, from evals/cases.jsonl or "
            "evals/search_hard.jsonl."
        ),
    )
    parser.add_argument("--goal", help="What the brief is for.")
    parser.add_argument(
        "--as-of", help="Tools see only mail sent before this (UTC, ISO)."
    )
    parser.add_argument(
        "--agent",
        choices=("baseline", "utility"),
        help="Which agent runs. Default: AGENT_KIND, else baseline.",
    )
    parser.add_argument(
        "--arm",
        choices=tuple(arm.value for arm in arms.Arm),
        help=(
            "Run this arm of the shared pipeline in place of an older "
            "agent. Needs the database (make db, make ingest)."
        ),
    )
    parser.add_argument(
        "--snapshot",
        help=(
            "With --arm: the label of a frozen memory snapshot, such as "
            "dev-500-v7. The search is held to its mail, and an arm "
            "that reads memory reads its claims."
        ),
    )
    parser.add_argument(
        "--memory-tokens",
        type=int,
        help="With --arm B: the most evidence tokens the memory may take.",
    )
    parser.add_argument("--max-steps", type=int, help="Most model calls.")
    parser.add_argument("--time-limit", type=float, help="Most seconds.")
    arguments = parser.parse_args(argv)
    if arguments.snapshot and not arguments.arm:
        parser.error("--snapshot goes with --arm")
    if not arguments.trigger and not arguments.case:
        parser.error("give a trigger (free text or a message id) or --case")
    if arguments.max_steps is not None and arguments.max_steps < 1:
        parser.error("--max-steps must be at least 1")
    if arguments.arm and arguments.agent:
        parser.error("give --arm or --agent, not both")
    return arguments


def _one_line(text: str, width: int) -> str:
    flat = " ".join(text.split())
    return flat if len(flat) <= width else f"{flat[: width - 3]}..."


def _step_line(number: int, step: traces.TraceStep) -> str:
    head = (
        f"{number:>2}  {step.kind.value:<5}  {step.name:<15}  "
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
    if "fused" in step.result:
        # The shared pipeline's search: both paths and the merged list.
        return (
            f"{head}  {len(step.result['by_text'])} by words, "
            f"{len(step.result['by_vector'])} by meaning"
            f"  -> {len(step.result['fused'])} merged"
            + (f"  ({step.note})" if step.note else "")
        )
    if "returned" in step.result:
        # A lookup of the utility agent.
        return (
            f"{head}  {_one_line(json.dumps(step.arguments), 50)}"
            f"  -> {step.result['returned']} found, "
            f"{step.result['added']} new"
        )
    items = step.result.get("results", step.result.get("messages", []))
    size = len(json.dumps(step.result, ensure_ascii=False))
    return (
        f"{head}  {_one_line(json.dumps(step.arguments), 50)}"
        f"  -> {len(items)} items, {size} chars"
    )


def _decisions(events: list[traces.RunEvent]) -> list[str]:
    """What the utility agent decided, one line per event that says so."""
    lines: list[str] = []
    for event in events:
        if event.kind is traces.EventKind.READING_FINISHED:
            rated = ", ".join(
                f"{state.kind.value} {state.likelihood:g}"
                for state in event.states
            )
            lines.append(f"needs        {rated}")
        elif event.kind is traces.EventKind.ITEM_TAKEN:
            row = event.rows[0]
            covered = ", ".join(
                f"{state.kind.value} {state.coverage:.2f}"
                for state in event.states
                if state.likelihood > 0
            )
            lines.append(
                f"take         {row.id}  score {row.score:5.2f}  "
                f"(value {row.value:.2f}, risk {row.risk:.2f}, "
                f"cost {row.cost:.2f})  via {'+'.join(row.routes)}"
            )
            lines.append(f"             coverage now: {covered}")
        elif event.kind is traces.EventKind.ITEM_SKIPPED:
            row = event.rows[0]
            lines.append(
                f"skip         {row.id}  score {row.score:5.2f}  {event.detail}"
            )
        elif event.kind is traces.EventKind.GATHERING_STOPPED:
            lines.append(f"stop         {event.detail}")
    return lines


def _rank(rank: int | None) -> str:
    return "-" if rank is None else str(rank)


def _controller(record: arms.PipelineRecord) -> list[str]:
    """What the controller of arms C to G planned and decided."""
    steering = record.controller
    if steering is None:
        return []
    lines: list[str] = []
    plan = steering.plan
    if plan is None:
        lines.append("plan         NONE: " + steering.exit_detail)
    else:
        levels = ", ".join(
            f"{kind.value} {level.value}"
            for kind, level in plan.levels().items()
        )
        lines.append(
            f"plan         {len(plan.lookups)} lookups, fixed before the "
            f"first search (sha256 {steering.plan_sha256[:16]})"
        )
        lines.append(f"             needs: {levels}")
        lines += [f"             missing: {one}" for one in plan.gaps]
        lines += [
            f"             {number}. {one.query}  ({one.purpose})"
            for number, one in enumerate(plan.lookups, start=1)
        ]
    estimate = steering.estimate
    if estimate is not None:
        numbers = ", ".join(
            f"{kind.value} {value:.2f}"
            for kind, value in estimate.likelihood.items()
        )
        lines.append(f"advice from  {estimate.source.value}: {numbers}")
    for turn in steering.turns:
        where = (
            f"plan {turn.planned_number}"
            if turn.planned_number is not None
            else "not in the plan"
        )
        told = f"lookup {turn.number}     {where}: kept {len(turn.kept_ids)}"
        if turn.kept_by is control.KeptBy.CONTROLLER:
            told += f" of {len(turn.shown_ids)} read"
        else:
            told += " by rank (no decision)"
        if turn.priority is not None:
            told += f", advised {turn.priority.value:.2f}"
        lines.append(told)
        decision = turn.decision
        if decision is not None:
            step = decision.step.value
            if decision.planned is not None:
                step += f" {decision.planned}"
            follow: dict[bool | None, str] = {
                True: ", as advised",
                False: ", against the advice",
            }
            lines.append(
                f"             then {step}{follow.get(turn.followed, '')}: "
                f"{decision.reason}"
            )
        lines += [f"             note: {one}" for one in turn.notes]
    lines.append(
        f"lookups end  {steering.exit.value}"
        + (f": {steering.exit_detail}" if steering.exit_detail else "")
    )
    lines += [f"DEGRADED     {one}" for one in steering.degraded_notes]
    lines += [f"not allowed  {one}" for one in steering.refused]
    return lines


def _pipeline(record: arms.PipelineRecord) -> list[str]:
    """What an arm of the shared pipeline searched, showed and used."""
    lines: list[str] = []
    ranks: dict[str, retrieval.Fused] = {}
    for number, found in enumerate(record.searches, start=1):
        ranks |= {hit.message_id: hit for hit in found.fused}
        if found.error:
            lines.append(f"search {number}     FAILED: {found.error}")
            continue
        lines.append(
            f"search {number}     {len(found.text_hits)} by words, "
            f"{len(found.vector_hits)} by meaning ({found.embedding_model})"
            f", {len(found.fused)} merged"
        )
        lines.append(
            f"             only mail sent before "
            f"{found.eligibility.cutoff or 'any time'}, mailbox "
            f"{found.eligibility.mailbox}"
        )
    packed = record.packed
    sent = record.writer_input
    read = record.memory
    lines += _controller(record)
    if read is not None:
        told = (
            "memory      "
            if sent is not None
            else "memory NOT shown, the writer was never called. Read:"
        )
        lines.append(
            f"{told} {len(read.slice.entries)} of "
            f"{len(read.slice.matched_ids)} matching claims, {read.tokens} "
            f"of {read.allowance_tokens} tokens, from "
            f"{len(read.source_ids)} mails (snapshot {read.snapshot_id})"
        )
    if packed is not None:
        # Packed mail was shown only if the writer was really called.
        told = (
            "shown       "
            if sent is not None
            else "NOT shown    the writer was never called. Packed:"
        )
        lines.append(
            f"{told} {len(packed.mails)} mails, {packed.tokens} of "
            f"{packed.budget} evidence tokens (estimated)"
        )
        for one in packed.mails:
            hit = ranks.get(one.message_id)
            where = (
                f"words {_rank(hit.text_rank)}, "
                f"meaning {_rank(hit.vector_rank)}"
                if hit is not None
                else ""
            )
            parts = "+".join(span.field for span in one.spans)
            lines.append(
                f"             {one.rank:>2}. {one.message_id}  "
                f"{one.tokens:>4} tokens  {where}  {parts}"
                + ("  cut" if one.cut else "")
            )
        reasons: dict[str, int] = {}
        for skipped in packed.skipped:
            reasons[skipped.reason] = reasons.get(skipped.reason, 0) + 1
        told = ", ".join(f"{count} {why}" for why, count in reasons.items())
        lines.append(
            f"left out     {len(packed.skipped)}"
            + (f": {told}" if told else "")
        )
    composed = record.proposed_input
    if sent is not None:
        lines.append(
            f"writer input {len(sent.system) + len(sent.prompt)} chars, "
            f"sha256 {sent.sha256[:16]}"
        )
    elif composed is not None:
        lines.append(
            f"writer input composed and never sent: "
            f"{len(composed.system) + len(composed.prompt)} chars, "
            f"sha256 {composed.sha256[:16]}"
        )
    usage = record.usage
    top = record.ceilings
    lines.append(
        f"used         {usage.retrieval_requests} of "
        f"{top.retrieval_requests} searches, {usage.evidence_tokens} of "
        f"{top.evidence_tokens} evidence tokens, {usage.model_requests} of "
        f"{top.model_requests} model requests, {usage.total_tokens} of "
        f"{top.total_tokens} tokens"
    )
    if record.refusal is not None:
        lines.append(
            f"refused      {record.refusal.resource.value}: "
            f"{record.refusal.detail}"
        )
    return lines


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
        f"agent        {run.agent}"
        + (f" (scoring config {run.scoring})" if run.scoring else ""),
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
    decisions = _decisions(trace.events)
    if decisions:
        lines += ["", "=== decisions ===", *decisions]
    if trace.pipeline is not None:
        title = f"=== pipeline, arm {trace.pipeline.arm.value} ==="
        lines += ["", title, *_pipeline(trace.pipeline)]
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
