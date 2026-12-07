"""SPIKE (throwaway): the raw loop rebuilt on PydanticAI, with the same two tools.

    spikes/.venv-pydanticai/bin/python spikes/pydanticai/spike.py fixtures/incidents/worker-hang

Same behaviour as incident_agent/loop.py, minus the week-2 guards:
- step cap (UsageLimits.request_limit), then one forced final report with tools off
- a trace of every model call and tool call (latency, tokens, arguments)
"""
import asyncio
import json
import sys
import time
from pathlib import Path
from typing import Literal, Optional

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv  # noqa: E402
from openai import AsyncOpenAI  # noqa: E402
from pydantic_ai import Agent, ModelRetry, RunContext, UsageLimitExceeded, capture_run_messages  # noqa: E402
from pydantic_ai.capabilities import AbstractCapability  # noqa: E402
from pydantic_ai.models.openai import OpenAIChatModel  # noqa: E402
from pydantic_ai.providers.openai import OpenAIProvider  # noqa: E402
from pydantic_ai.usage import UsageLimits  # noqa: E402

from incident_agent import tools as raw_tools  # noqa: E402
from incident_agent.llm import load_config  # noqa: E402
from incident_agent.loop import FINALISE_PROMPT, SYSTEM_PROMPT  # noqa: E402

PROMPT = SYSTEM_PROMPT


class Tracer(AbstractCapability):
    """Times every model call and tool call and keeps them as trace steps."""

    def __init__(self):
        self.steps = []

    async def wrap_model_request(self, ctx, *, request_context, handler):
        t0 = time.monotonic()
        response = await handler(request_context)
        self.steps.append({
            'kind': 'model', 'latency_ms': int((time.monotonic() - t0) * 1000),
            'input_tokens': response.usage.input_tokens, 'output_tokens': response.usage.output_tokens,
            'tool_calls': [{'name': p.tool_name, 'arguments': p.args_as_json_str()}
                           for p in response.parts if p.part_kind == 'tool-call'],
            'text': ''.join(p.content for p in response.parts if p.part_kind == 'text')[:300],
        })
        return response

    async def wrap_tool_execute(self, ctx, *, call, tool_def, args, handler):
        t0 = time.monotonic()
        step = {'kind': 'tool', 'name': call.tool_name, 'arguments': call.args_as_json_str(), 'ok': True}
        try:
            result = await handler(args)
            step['total_matches'] = result.get('total_matches') if isinstance(result, dict) else None
            return result
        except ModelRetry as exc:
            step.update(ok=False, error=str(exc))
            raise
        finally:
            step['latency_ms'] = int((time.monotonic() - t0) * 1000)
            self.steps.append(step)


def query_logs(ctx: RunContext[raw_tools.Incident], contains: Optional[str] = None, start: Optional[str] = None,
               end: Optional[str] = None,
               min_severity: Optional[Literal['DEBUG', 'INFO', 'WARNING', 'ERROR', 'CRITICAL']] = None,
               kind: Optional[Literal['app', 'request']] = None, newest_first: bool = False,
               limit: int = 20) -> dict:
    """Search the production service logs (app log lines and HTTP requests).

    Returns matching entries oldest first (or newest first), the total number of matches,
    and the time windows the logs cover. Use narrow filters: results are capped.

    Args:
        contains: Case-insensitive text to match in the message or request URL. Separate alternatives with '|'.
        start: ISO 8601 UTC start, e.g. 2026-11-25T10:00:00Z
        end: ISO 8601 UTC end
        min_severity: Lowest severity to include.
        kind: 'app' for log lines, 'request' for HTTP requests.
        newest_first: Return the most recent matches first.
        limit: Max entries to return (1-100, default 20).
    """
    try:
        return raw_tools.query_logs(ctx.deps, contains=contains, start=start, end=end, min_severity=min_severity,
                                    kind=kind, newest_first=newest_first, limit=limit)
    except raw_tools.ToolError as exc:
        raise ModelRetry(str(exc)) from exc   # the error goes back to the model as a retry prompt


def get_service_status(ctx: RunContext[raw_tools.Incident]) -> dict:
    """The production service: serving revision, commit, instance count, resource settings,
    dependencies, and recent deploys of production and staging."""
    return raw_tools.get_service_status(ctx.deps)


async def investigate(incident_path: Path, max_steps: int = 15):
    load_dotenv(ROOT / '.env')
    config = load_config()
    client = AsyncOpenAI(base_url=config.base_url, api_key=config.api_key,
                         timeout=config.timeout, max_retries=config.max_retries)
    model = OpenAIChatModel(config.model, provider=OpenAIProvider(openai_client=client))
    incident = raw_tools.Incident(incident_path)
    tracer = Tracer()
    agent = Agent(model, deps_type=raw_tools.Incident, instructions=PROMPT.format(system_map=incident.system_map),
                  tools=[query_logs, get_service_status], capabilities=[tracer], retries=2)

    started = time.monotonic()
    with capture_run_messages() as messages:
        try:
            result = await agent.run(incident.report, deps=incident,
                                     usage_limits=UsageLimits(request_limit=max_steps))
            report, stop = result.output, 'answered'
        except UsageLimitExceeded:
            # Same as the raw loop: one more call with tools off to force the report.
            result = await agent.run(FINALISE_PROMPT, deps=incident, message_history=messages,
                                     model_settings={'tool_choice': 'none'})
            report, stop = result.output, 'max_steps'

    trace = {'incident': incident.path.name, 'backend': config.backend, 'model': config.model,
             'framework': 'pydantic-ai', 'stop_reason': stop, 'total_ms': int((time.monotonic() - started) * 1000),
             'input_tokens': sum(s.get('input_tokens') or 0 for s in tracer.steps),
             'output_tokens': sum(s.get('output_tokens') or 0 for s in tracer.steps),
             'steps': tracer.steps, 'report': report}
    return trace


def main():
    incident_path = Path(sys.argv[1])
    trace = asyncio.run(investigate(incident_path, int(sys.argv[2]) if len(sys.argv) > 2 else 15))
    for i, s in enumerate(trace['steps'], 1):
        if s['kind'] == 'model':
            calls = ', '.join(f"{c['name']}({c['arguments']})" for c in s['tool_calls']) or 'final answer'
            print(f"{i:>2}. model {s['latency_ms']:>6} ms  {s['input_tokens']}/{s['output_tokens']} tok -> {calls}")
        else:
            print(f"{i:>2}. tool  {s['latency_ms']:>6} ms  {s['name']} {'ok' if s['ok'] else 'ERROR'}"
                  f"  matches={s.get('total_matches')}")
    print(f"\nStopped: {trace['stop_reason']}  {trace['total_ms'] / 1000:.1f}s  "
          f"tokens {trace['input_tokens']}/{trace['output_tokens']}\n\n{trace['report']}")
    out = ROOT / 'traces' / f"spike-pydanticai-{incident_path.name}-{time.strftime('%Y%m%d-%H%M%S')}.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(trace, indent=2, ensure_ascii=False))
    print(f'\nTrace saved to {out}')


if __name__ == '__main__':
    main()
