"""The same assessment on pydantic-ai, for the Week 1 framework comparison (DECISIONS.md).

Same prompt, same Toolbox (so the same evidence gate, the same proof checks, the same permission prompt), same
RunResult. Only the loop is different: pydantic-ai drives the model <-> tool turns instead of loop.py.

    uv run python -m evals.run_evals --loop framework
"""
import json
import os
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

from pydantic_ai import Agent, RunContext, Tool
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.profiles.openai import OpenAIModelProfile
from pydantic_ai.providers.openai import OpenAIProvider
from pydantic_ai.usage import UsageLimits

from verity import prompts
from verity.agent.loop import RunResult
from verity.agent.tools import Toolbox
from verity.agent.trace import Tracer
from verity.sources.env import CompanyEnv


def _model(name: str | None = None) -> OpenAIChatModel:
    return OpenAIChatModel(name or os.getenv("VERITY_MODEL", "claude"),
                           provider=OpenAIProvider(base_url=os.getenv("OPENAI_BASE_URL", "http://127.0.0.1:8787/v1"),
                                                   api_key=os.getenv("OPENAI_API_KEY", "local-dev")),
                           # subAPI emulates tool calls and rejects OpenAI's "strict" schemas; the raw loop never sent it
                           profile=OpenAIModelProfile(openai_supports_strict_tool_definition=False))


def run_assessment_framework(env: CompanyEnv, model_name: str | None = None, trace_dir: str | Path = "traces",
                             max_steps: int = 20, on_event=None) -> RunResult:
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S") + "-" + uuid.uuid4().hex[:6]
    tracer = Tracer(Path(trace_dir) / f"{run_id}.jsonl", on_event)
    box = Toolbox(env)
    prompt = prompts.system_prompt("assessor")
    tracer.event("run_start", run_id=run_id, company=env.company, max_steps=max_steps, loop="pydantic-ai",
                 prompt={"name": prompt.name, "version": prompt.version, "mode": prompt.mode, "sha": prompt.sha})

    def make(schema: dict) -> Tool:
        name = schema["function"]["name"]

        def call(ctx: RunContext, **args) -> str:
            box.ledger.turn = ctx.run_step  # "evidence from an earlier turn" = an earlier model request
            if box.done:
                return "SKIPPED: the assessment already finished."
            start = time.perf_counter()
            result = box.call(name, json.dumps(args))
            status = result.split(":", 1)[0] if result.startswith(("ERROR", "REJECTED")) else "ok"
            tracer.event("tool_call", step=ctx.run_step, name=name, args=json.dumps(args), status=status,
                         result_chars=len(result), latency_ms=int((time.perf_counter() - start) * 1000),
                         result=result[:1000])
            return result
        # sequential: the Toolbox ledger is not thread-safe, and evidence order must be deterministic
        return Tool.from_schema(call, name, schema["function"]["description"], schema["function"]["parameters"],
                                takes_ctx=True, sequential=True)

    agent = Agent(_model(model_name), system_prompt=prompt.text, tools=[make(s) for s in box.schemas()])
    t0, stop, steps, p_tok, c_tok = time.perf_counter(), "finished", 0, 0, 0
    try:
        res = agent.run_sync("Assess this company:\n" + json.dumps(env.company, indent=2),
                             usage_limits=UsageLimits(request_limit=max_steps))
        u = res.usage
        steps, p_tok, c_tok = u.requests, u.input_tokens or 0, u.output_tokens or 0
        if not box.done:
            stop = "no_tool_calls"  # the model answered in text without calling finish
    except Exception as e:  # UsageLimitExceeded or a gateway error: report the run as unfinished, never clean
        stop = "max_steps" if "limit" in type(e).__name__.lower() else "error"
        tracer.event("error", message=f"{type(e).__name__}: {str(e)[:300]}")

    result = RunResult(run_id, box.findings, box.unknowns, box.not_assessed, box.withdrawn, box.summary, stop, steps,
                       box.rejected, p_tok, c_tok, int((time.perf_counter() - t0) * 1000), tracer.path, box.sources)
    tracer.event("run_end", stop_reason=stop, steps=steps, findings=[f.weakness for f in box.findings],
                 rejected=box.rejected, prompt_tokens=p_tok, completion_tokens=c_tok, latency_ms=result.latency_ms)
    tracer.close()
    return result
