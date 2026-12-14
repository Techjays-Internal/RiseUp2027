"""The agent loop, written by hand: model -> tool calls -> results -> repeat until finish or a cap."""
import json
import os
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
MAX_REPEATS = 2  # the same tool with the same arguments may run twice; a third identical call is refused
MAX_STUCK = 3  # after this many refused repeats in a row the run is stopped as a loop
MAX_TOKENS = 250_000  # per run, input + output; a normal run is about 55k, so this stops runaways, not real work
CONTEXT_CHARS = 120_000  # beyond this, the oldest tool results are shortened (a normal run stays well under it)


@dataclass
class RunResult:
    run_id: str
    findings: list[Finding]
    unknowns: list[str]
    not_assessed: list[str]
    withdrawn: list[tuple[str, str]]
    summary: str
    stop_reason: str  # finished | max_steps | no_tool_calls | budget | loop
    steps: int
    rejected: int
    prompt_tokens: int
    completion_tokens: int
    latency_ms: int
    trace_path: Path
    sources: list[str] = field(default_factory=list)
    questions: dict[str, str] = field(default_factory=dict)  # owner-answer source id -> question asked
    evidence: dict[str, tuple[str, str]] = field(default_factory=dict)  # source id -> (tool, full text), for the report


def cost_usd(prompt_tokens: int, completion_tokens: int) -> float | None:
    """Dollars for a call, from VERITY_PRICE_IN_PER_M / VERITY_PRICE_OUT_PER_M (dollars per million tokens, set them to
    your provider's list price). None when no price is set: the dev gateway is a subscription, so there is no real price."""
    price_in, price_out = float(os.getenv("VERITY_PRICE_IN_PER_M") or 0), float(os.getenv("VERITY_PRICE_OUT_PER_M") or 0)
    if not (price_in or price_out):
        return None
    return round((prompt_tokens * price_in + completion_tokens * price_out) / 1e6, 5)


def _key(name: str, args) -> tuple[str, str]:
    """A tool call's identity, so the same arguments written in another order still match."""
    try:
        return name, json.dumps(json.loads(args), sort_keys=True)
    except (TypeError, ValueError):
        return name, str(args)


def _shrink(messages: list[dict], limit: int = CONTEXT_CHARS) -> int:
    """Keep a long run under `limit` characters by cutting the oldest tool results to a stub. The full text stays in
    the evidence ledger; the system prompt, first request and last 4 messages are never touched. Returns how many
    were cut. ponytail: a character count, not tokens; summarise old steps if runs ever get long enough to matter."""
    total = sum(len(m.get("content") or "") for m in messages)
    cut = 0
    for m in messages[2:-4]:
        if total <= limit:
            break
        text = m.get("content") or ""
        if m["role"] == "tool" and len(text) > 300:
            m["content"] = text[:300] + f" ... [shortened, {len(text) - 300} more characters; call the tool again if you need the exact text]"
            total -= len(text) - len(m["content"])
            cut += 1
    return cut


def run_assessment(env: CompanyEnv, model: ChatModel, trace_dir: str | Path = "traces",
                   max_steps: int = 20, on_event=None, max_tokens: int = MAX_TOKENS) -> RunResult:
    """One assessment. If the model never managed to call a tool (gateway hiccup), try once more:
    a run that checked nothing must never look like a clean result."""
    result = _run_once(env, model, trace_dir, max_steps, on_event, max_tokens)
    if result.stop_reason == "no_tool_calls" and result.steps <= 2:
        result = _run_once(env, model, trace_dir, max_steps, on_event, max_tokens)
    return result


def _run_once(env: CompanyEnv, model: ChatModel, trace_dir, max_steps: int, on_event, max_tokens: int) -> RunResult:
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S") + "-" + uuid.uuid4().hex[:6]
    tracer = Tracer(Path(trace_dir) / f"{run_id}.jsonl", on_event)
    box = Toolbox(env)
    prompt = prompts.system_prompt("assessor")
    # Static system prompt first, per-run company data last: a byte-identical prefix the provider can cache.
    messages = [{"role": "system", "content": prompt.text},
                {"role": "user", "content": "Assess this company:\n" + json.dumps(env.company, indent=2)}]
    tracer.event("run_start", run_id=run_id, company=env.company, max_steps=max_steps, max_tokens=max_tokens,
                 prompt={"name": prompt.name, "version": prompt.version, "mode": prompt.mode, "sha": prompt.sha})
    steps = p_tok = c_tok = silent = stuck = 0
    seen: dict[tuple[str, str], int] = {}
    stop = "max_steps"
    t0 = time.perf_counter()

    while steps < max_steps:
        if p_tok + c_tok >= max_tokens:
            stop = "budget"
            break
        steps += 1
        if cut := _shrink(messages):
            seen.clear()  # the stub tells the model to call a tool again for the exact text, so that must be allowed
            tracer.event("context_shortened", step=steps, results_cut=cut)
        reply = model.complete(messages, box.schemas())
        p_tok += reply.prompt_tokens
        c_tok += reply.completion_tokens
        calls = reply.message.get("tool_calls") or []
        tracer.event("model_call", step=steps, model=reply.model, prompt_tokens=reply.prompt_tokens,
                     cached_tokens=reply.cached_tokens,
                     completion_tokens=reply.completion_tokens, latency_ms=reply.latency_ms,
                     cost_usd=cost_usd(reply.prompt_tokens, reply.completion_tokens),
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
            elif name != "finish" and seen.get(_key(name, args), 0) >= MAX_REPEATS:
                stuck += 1
                result = (f"SKIPPED: you already made this exact call {MAX_REPEATS} times and have its result above. "
                          "Use a different tool or different arguments, or call finish.")
                tracer.event("repeat_blocked", step=steps, name=name, args=args)
            else:
                stuck = 0  # only refusals in a row count as a loop
                seen[_key(name, args)] = seen.get(_key(name, args), 0) + 1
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
        if stuck >= MAX_STUCK:
            stop = "loop"
            break

    result = RunResult(run_id, box.findings, box.unknowns, box.not_assessed, box.withdrawn, box.summary, stop, steps, box.rejected, p_tok, c_tok,
                       int((time.perf_counter() - t0) * 1000), tracer.path, box.sources, box.asked, box.ledger.items())
    tracer.event("run_end", stop_reason=stop, steps=steps, findings=[f.weakness for f in box.findings],
                 withdrawn=box.withdrawn,
                 rejected=box.rejected, unknowns=box.unknowns, not_assessed=box.not_assessed, prompt_tokens=p_tok, completion_tokens=c_tok,
                 cost_usd=cost_usd(p_tok, c_tok), latency_ms=result.latency_ms)
    tracer.close()
    return result
