"""STEP 4 - The raw agent loop: no framework, just the Anthropic SDK and a for-loop.

Run:  uv run python -m research_agent.raw_loop "your research question"

The whole idea of an agent fits in this file:

    1. send question + tool definitions to Claude
    2. Claude replies, either with an answer or with "please run tool X with input Y"
    3. our code runs the tool and sends the result back
    4. repeat until Claude calls write_report (done) or we hit MAX_STEPS (safety stop)
"""

import json
import sys
import time

import anthropic

from research_agent.config import settings
from research_agent.prompts import NUDGE, system_prompt
from research_agent.tools import TOOL_SCHEMAS, ToolContext, run_tool
from research_agent.tracing import Tracer

EFFORT = "medium"  # how hard Claude thinks per call: low / medium / high

# Windows terminals default to an old encoding; make sure web text (e.g. "→", "é") prints.
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

# The instructions Claude follows for the whole run (shared with the LangGraph agent).
SYSTEM_PROMPT = system_prompt()


def run_agent(question: str) -> dict:
    # Reads ANTHROPIC_API_KEY from .env. The SDK retries 429/5xx/connection errors with
    # exponential backoff; timeout stops one hung call from freezing the whole run.
    client = anthropic.Anthropic(max_retries=settings.api_max_retries, timeout=settings.api_timeout_s)
    ctx = ToolContext(max_pages=settings.max_pages, min_domains=settings.min_domains)  # per-run memory for the tools
    tracer = Tracer(question, settings.model, max_steps=settings.max_steps,
                    max_pages=settings.max_pages, effort=EFFORT, agent="raw_loop")

    # The conversation. Claude is stateless, so we resend this whole list on every call.
    messages = [{"role": "user", "content": question}]
    stop = "max_steps"  # why the run ended; overwritten below if it ends any other way

    print(f"\nQUESTION: {question}\nMODEL: {settings.model} | max steps: {settings.max_steps} | "
          f"page budget: {settings.max_pages}\nTRACE: {tracer.path}\n")

    for step in range(1, settings.max_steps + 1):
        # ---- 1. MODEL CALL: send everything, get Claude's next move ---------------------
        t0 = time.perf_counter()
        try:
            response = client.beta.messages.create(
                model=settings.model,
                max_tokens=16000,
                system=SYSTEM_PROMPT,
                tools=TOOL_SCHEMAS,           # all tool definitions, sent on every call
                messages=messages,            # full conversation so far
                output_config={"effort": EFFORT},  # how hard Claude thinks; "low" = cheaper/faster
                # If a safety filter wrongly declines, the API retries on a fallback model for us.
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
            )
        except anthropic.APIError as e:  # network / rate limit / bad request after SDK retries
            print(f"   API error: {e}")
            stop = f"api_error: {type(e).__name__}"
            break
        latency = time.perf_counter() - t0

        text = "\n".join(b.text for b in response.content if b.type == "text").strip()
        tool_requests = [{"id": b.id, "name": b.name, "input": b.input}
                         for b in response.content if b.type == "tool_use"]
        tracer.model_call(step, latency, response.usage, response.stop_reason, text, tool_requests)

        print(f"── Step {step} ── model call: {latency:.1f}s, tokens in/out "
              f"{response.usage.input_tokens}/{response.usage.output_tokens}, stop_reason={response.stop_reason}")
        if text:  # what Claude "said" this turn (short note before tool calls, or an answer)
            print(f"   Claude: {text[:300]}")

        # Save Claude's turn in the conversation EXACTLY as returned (incl. tool_use and
        # thinking blocks) - the API needs them back unchanged on the next call.
        messages.append({"role": "assistant", "content": response.content})

        # ---- 2. Did Claude stop instead of asking for a tool? ---------------------------
        if response.stop_reason in ("refusal", "max_tokens"):
            print(f"   Stopped by the model: {response.stop_reason}")
            stop = response.stop_reason
            break
        if response.stop_reason != "tool_use":
            # Claude answered in plain text without calling write_report: nudge it.
            print("   (No report submitted - asking Claude to use write_report.)")
            messages.append({"role": "user", "content": NUDGE})
            continue

        # ---- 3. TOOL CALLS: run every tool Claude asked for ----------------------------
        tool_results = []
        for req in tool_requests:
            print(f"   → {req['name']}({_short_args(req['input'])})")
            t0 = time.perf_counter()
            result = run_tool(req["name"], req["input"], ctx)
            tool_latency = time.perf_counter() - t0
            tracer.tool_call(step, req["name"], req["input"], result, tool_latency)
            print(f"     ← {_summarize(req['name'], result)}  ({tool_latency:.1f}s)")
            tool_results.append({
                "type": "tool_result",
                "tool_use_id": req["id"],         # links this result to Claude's request
                "content": json.dumps(result, ensure_ascii=False),
                "is_error": "error" in result,    # tells Claude this call failed
            })

        # ---- 4. Send ALL results back in one user message, then loop --------------------
        messages.append({"role": "user", "content": tool_results})

        if ctx.report_path:  # write_report succeeded -> research is finished
            stop = "report_saved"
            break

    if stop == "max_steps":
        print(f"\n!! Stopped: reached MAX_STEPS ({settings.max_steps}) without a final report.")

    # ---- Run summary (also written as the last line of the trace) ----------------------
    summary = tracer.run_end(stop, ctx.report_path, pages_read=len(ctx.fetched_urls))
    cost = f"${summary['cost_usd']:.4f}" if summary["cost_usd"] is not None else "n/a"
    print(f"\n{'=' * 70}")
    print(f"Stop: {stop} | steps: {summary['steps']} | tool calls: {summary['tool_calls']} "
          f"({summary['tool_errors']} errors) | pages read: {summary['pages_read']}")
    print(f"Tokens in/out: {summary['input_tokens']}/{summary['output_tokens']} | est. cost: {cost} "
          f"| time: {summary['total_latency_s']:.1f}s")
    print(f"Report: {ctx.report_path or 'none'}\nTrace:  {tracer.path}")
    return {**summary, "trace_path": str(tracer.path)}


# --- small helpers for readable terminal output ----------------------------------------
def _short_args(args: dict) -> str:
    parts = []
    for k, v in args.items():
        if k == "markdown":
            v = f"<{len(v)} chars>"
        elif k == "sources":
            v = f"<{len(v)} sources>"
        parts.append(f"{k}={v!r}")
    return ", ".join(parts)


def _summarize(tool: str, result: dict) -> str:
    if "error" in result:
        return f"ERROR: {result['error']}"
    if tool == "web_search":
        return f"{len(result['results'])} results"
    if tool == "fetch_page":
        return f"read '{result['title'][:60]}' ({len(result['text'])} chars, {result['pages_left']} pages left)"
    if tool == "write_report":
        return f"{result['status']}: {result.get('path') or result.get('problems')}"
    return str(result)[:100]


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit('Usage: uv run python -m research_agent.raw_loop "your research question"')
    run_agent(" ".join(sys.argv[1:]))
