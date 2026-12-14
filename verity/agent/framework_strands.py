"""The same assessment on Strands Agents, a fourth framework in the Week 1 comparison (DECISIONS.md).

Same prompt, same Toolbox (evidence gate, proof checks, finish guard, permission prompt), same RunResult. Only the loop
differs. Out of the box: no nudge and no retry. Strands is in the `compare` dependency group:

    uv sync --group compare
    uv run python -m evals.run_evals --loop strands
"""
import json
import os
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

from strands import Agent
from strands.hooks import BeforeModelCallEvent
from strands.models.openai import OpenAIModel
from strands.tools.executors import SequentialToolExecutor
from strands.types._events import ToolResultEvent
from strands.types.tools import AgentTool

from verity import prompts
from verity.agent.loop import RunResult
from verity.agent.tools import Toolbox
from verity.agent.trace import Tracer
from verity.sources.env import CompanyEnv


def run_assessment_strands(env: CompanyEnv, model_name: str | None = None, trace_dir: str | Path = "traces",
                           max_steps: int = 20, on_event=None) -> RunResult:
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S") + "-" + uuid.uuid4().hex[:6]
    tracer = Tracer(Path(trace_dir) / f"{run_id}.jsonl", on_event)
    box = Toolbox(env)
    prompt = prompts.system_prompt("assessor")
    tracer.event("run_start", run_id=run_id, company=env.company, max_steps=max_steps, loop="strands",
                 prompt={"name": prompt.name, "version": prompt.version, "mode": prompt.mode, "sha": prompt.sha})
    agent: Agent  # set below; the tools reach it to end the run once finish is called

    class VerityTool(AgentTool):
        def __init__(self, schema: dict):
            super().__init__()
            f = schema["function"]
            self._spec = {"name": f["name"], "description": f["description"], "inputSchema": {"json": f["parameters"]}}

        @property
        def tool_name(self) -> str:
            return self._spec["name"]

        @property
        def tool_spec(self):
            return self._spec

        @property
        def tool_type(self) -> str:
            return "verity"

        async def stream(self, tool_use, invocation_state, **kwargs):
            name, args_json = self.tool_name, json.dumps(tool_use["input"])
            if box.done:
                result = "SKIPPED: the assessment already finished."
            else:
                start = time.perf_counter()
                result = box.call(name, args_json)
                status = result.split(":", 1)[0] if result.startswith(("ERROR", "REJECTED")) else "ok"
                tracer.event("tool_call", step=box.ledger.turn, name=name, args=args_json, status=status,
                             result_chars=len(result), latency_ms=int((time.perf_counter() - start) * 1000),
                             result=result[:1000])
                if box.done:
                    agent.cancel(after_current_tools=True)  # Strands would otherwise ask the model again
            yield ToolResultEvent({"toolUseId": tool_use["toolUseId"], "status": "success",
                                   "content": [{"text": result}]})

    state = {"calls": 0, "hit_max": False}

    def before_model(event: BeforeModelCallEvent) -> None:
        if state["calls"] >= max_steps:
            state["hit_max"] = True
            event.cancel = "max_steps"
            return
        state["calls"] += 1
        box.ledger.turn += 1  # "evidence from an earlier turn" = an earlier model response

    # OpenAI "client_args" go to the AsyncOpenAI constructor. max_retries=0: no hidden retry (the SDK default is 2)
    model = OpenAIModel(client_args={"base_url": os.getenv("OPENAI_BASE_URL", "http://127.0.0.1:8787/v1"),
                                     "api_key": os.getenv("OPENAI_API_KEY", "local-dev"), "max_retries": 0,
                                     "timeout": 180},
                        model_id=model_name or os.getenv("VERITY_MODEL", "claude"))
    # tool_executor: the default runs tools concurrently, the evidence ledger is not thread-safe
    # retry_strategy=None: one model attempt, no backoff retry (the default retries 6 times)
    # callback_handler=None: the default prints the streamed text to stdout
    agent = Agent(model=model, system_prompt=prompt.text, tools=[VerityTool(s) for s in box.schemas()],
                  tool_executor=SequentialToolExecutor(), retry_strategy=None, callback_handler=None,
                  hooks=[before_model])
    t0, stop, p_tok, c_tok = time.perf_counter(), "finished", 0, 0
    try:
        res = agent("Assess this company:\n" + json.dumps(env.company, indent=2))
        u = res.metrics.accumulated_usage
        p_tok, c_tok = u["inputTokens"], u["outputTokens"]
        if not box.done:
            stop = "max_steps" if state["hit_max"] else "no_tool_calls"
    except Exception as e:  # a gateway error: report the run as unfinished, never clean
        stop = "error"
        tracer.event("error", message=f"{type(e).__name__}: {str(e)[:300]}")

    result = RunResult(run_id, box.findings, box.unknowns, box.not_assessed, box.withdrawn, box.summary, stop,
                       state["calls"], box.rejected, p_tok, c_tok, int((time.perf_counter() - t0) * 1000),
                       tracer.path, box.sources)
    tracer.event("run_end", stop_reason=stop, steps=state["calls"], findings=[f.weakness for f in box.findings],
                 rejected=box.rejected, prompt_tokens=p_tok, completion_tokens=c_tok, latency_ms=result.latency_ms)
    tracer.close()
    return result
