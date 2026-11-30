"""The agent loop, written by hand: model -> tool calls -> results -> repeat until finish or a cap."""
import json
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from verity.sources.env import CompanyEnv
from verity.agent.llm import ChatModel
from verity import prompts
from verity.agent.tools import Finding, Toolbox
from verity.agent.trace import Tracer

NUDGE = prompts.text("assessor", "nudge.md")
MAX_CALLS_PER_TURN = 8


@dataclass
class RunResult:
    run_id: str
    findings: list[Finding]
    unknowns: list[str]
    not_assessed: list[str]
    withdrawn: list[tuple[str, str]]
    summary: str
    stop_reason: str  # finished | max_steps | no_tool_calls
    steps: int
    rejected: int
    prompt_tokens: int
    completion_tokens: int
    latency_ms: int
    trace_path: Path
    sources: list[str] = field(default_factory=list)
    questions: dict[str, str] = field(default_factory=dict)  # owner-answer source id -> question asked
    evidence: dict[str, tuple[str, str]] = field(default_factory=dict)  # source id -> (tool, full text), for the report


def run_assessment(env: CompanyEnv, model: ChatModel, trace_dir: str | Path = "traces",
                   max_steps: int = 20, on_event=None) -> RunResult:
    """One assessment. If the model never managed to call a tool (gateway hiccup), try once more:
    a run that checked nothing must never look like a clean result."""
    result = _run_once(env, model, trace_dir, max_steps, on_event)
    if result.stop_reason == "no_tool_calls" and result.steps <= 2:
        result = _run_once(env, model, trace_dir, max_steps, on_event)
    return result


def _run_once(env: CompanyEnv, model: ChatModel, trace_dir, max_steps: int, on_event) -> RunResult:
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S") + "-" + uuid.uuid4().hex[:6]
    tracer = Tracer(Path(trace_dir) / f"{run_id}.jsonl", on_event)
    box = Toolbox(env)
    prompt = prompts.system_prompt("assessor")
    # Static system prompt first, per-run company data last: a byte-identical prefix the provider can cache.
    messages = [{"role": "system", "content": prompt.text},
                {"role": "user", "content": "Assess this company:\n" + json.dumps(env.company, indent=2)}]
    tracer.event("run_start", run_id=run_id, company=env.company, max_steps=max_steps,
                 prompt={"name": prompt.name, "version": prompt.version, "mode": prompt.mode, "sha": prompt.sha})
    steps = p_tok = c_tok = silent = 0
    stop = "max_steps"
    t0 = time.perf_counter()

    while steps < max_steps:
        steps += 1
        reply = model.complete(messages, box.schemas())
        p_tok += reply.prompt_tokens
        c_tok += reply.completion_tokens
        calls = reply.message.get("tool_calls") or []
        tracer.event("model_call", step=steps, model=reply.model, prompt_tokens=reply.prompt_tokens,
                     cached_tokens=reply.cached_tokens,
                     completion_tokens=reply.completion_tokens, latency_ms=reply.latency_ms,
                     tool_calls=[c["function"]["name"] for c in calls], text=(reply.message.get("content") or "")[:500])
        messages.append(reply.message)

        if not calls:
            silent += 1
            if silent >= 2:
                stop = "no_tool_calls"
                break
            messages.append({"role": "user", "content": NUDGE})
            continue
        silent = 0
        box.ledger.turn = steps

        for n, c in enumerate(calls):
            name, args = c["function"]["name"], c["function"]["arguments"]
            start = time.perf_counter()
            if box.done:
                result = "SKIPPED: the assessment already finished."
            elif n >= MAX_CALLS_PER_TURN:
                result = f"SKIPPED: at most {MAX_CALLS_PER_TURN} tool calls per turn."
            else:
                result = box.call(name, args)
            if result.startswith("SKIPPED"):
                messages.append({"role": "tool", "tool_call_id": c["id"], "content": result})
                continue
            status = result.split(":", 1)[0] if result.startswith(("ERROR", "REJECTED")) else "ok"
            tracer.event("tool_call", step=steps, name=name, args=args, status=status, result_chars=len(result),
                         latency_ms=int((time.perf_counter() - start) * 1000), result=result[:1000])
            messages.append({"role": "tool", "tool_call_id": c["id"], "content": result})
        if box.done:
            stop = "finished"
            break

    result = RunResult(run_id, box.findings, box.unknowns, box.not_assessed, box.withdrawn, box.summary, stop, steps, box.rejected, p_tok, c_tok,
                       int((time.perf_counter() - t0) * 1000), tracer.path, box.sources, box.asked, box.ledger.items())
    tracer.event("run_end", stop_reason=stop, steps=steps, findings=[f.weakness for f in box.findings],
                 withdrawn=box.withdrawn,
                 rejected=box.rejected, unknowns=box.unknowns, not_assessed=box.not_assessed, prompt_tokens=p_tok, completion_tokens=c_tok,
                 latency_ms=result.latency_ms)
    tracer.close()
    return result
