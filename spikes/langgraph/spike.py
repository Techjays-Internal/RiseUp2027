"""SPIKE (throwaway): the raw loop rebuilt on LangGraph, with the same two tools.

    spikes/.venv-langgraph/bin/python spikes/langgraph/spike.py fixtures/incidents/worker-hang [max_steps]

The loop is an explicit graph:

    START -> agent --(tool calls)--> tools --(under the cap)--> agent ...
                   --(no tool calls)--> END     --(step cap hit)--> finalise -> END

Same behaviour as incident_agent/loop.py, minus the week-2 guards.
"""
import json
import sys
import time
from pathlib import Path
from typing import Annotated, Literal, Optional, TypedDict

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv  # noqa: E402
from langchain_core.messages import AnyMessage, HumanMessage, SystemMessage  # noqa: E402
from langchain_core.tools import ToolException, tool  # noqa: E402
from langchain_openai import ChatOpenAI  # noqa: E402
from langgraph.graph import END, START, StateGraph  # noqa: E402
from langgraph.graph.message import add_messages  # noqa: E402
from langgraph.prebuilt import ToolNode  # noqa: E402

from incident_agent import tools as raw_tools  # noqa: E402
from incident_agent.llm import load_config  # noqa: E402
from incident_agent.loop import FINALISE_PROMPT, SYSTEM_PROMPT  # noqa: E402

PROMPT = SYSTEM_PROMPT


class State(TypedDict):
    messages: Annotated[list[AnyMessage], add_messages]
    model_calls: int


def build(incident: raw_tools.Incident, llm: ChatOpenAI, max_steps: int, steps: list):
    @tool(parse_docstring=True)
    def query_logs(contains: Optional[str] = None, start: Optional[str] = None, end: Optional[str] = None,
                   min_severity: Optional[Literal['DEBUG', 'INFO', 'WARNING', 'ERROR', 'CRITICAL']] = None,
                   kind: Optional[Literal['app', 'request']] = None, newest_first: bool = False,
                   limit: int = 20) -> str:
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
        args = dict(contains=contains, start=start, end=end, min_severity=min_severity, kind=kind,
                    newest_first=newest_first, limit=limit)
        t0 = time.monotonic()
        step = {'kind': 'tool', 'name': 'query_logs',
                'arguments': json.dumps({k: v for k, v in args.items() if v is not None}), 'ok': True}
        try:
            result = raw_tools.query_logs(incident, **args)
            step['total_matches'] = result['total_matches']
            return json.dumps(result, ensure_ascii=False)
        except raw_tools.ToolError as exc:
            step.update(ok=False, error=str(exc))
            raise ToolException(str(exc)) from exc   # ToolNode returns it to the model as the tool result
        finally:
            step['latency_ms'] = int((time.monotonic() - t0) * 1000)
            steps.append(step)

    @tool
    def get_service_status() -> str:
        """The production service: serving revision, commit, instance count, resource settings,
        dependencies, and recent deploys of production and staging."""
        t0 = time.monotonic()
        result = json.dumps(raw_tools.get_service_status(incident), ensure_ascii=False)
        steps.append({'kind': 'tool', 'name': 'get_service_status', 'arguments': '{}', 'ok': True,
                      'latency_ms': int((time.monotonic() - t0) * 1000)})
        return result

    tools = [query_logs, get_service_status]
    llm_with_tools = llm.bind_tools(tools, tool_choice='auto')

    def call_model(model, messages, **extra):
        t0 = time.monotonic()
        reply = model.invoke(messages)
        usage = reply.usage_metadata or {}
        steps.append({'kind': 'model', 'latency_ms': int((time.monotonic() - t0) * 1000),
                      'input_tokens': usage.get('input_tokens'), 'output_tokens': usage.get('output_tokens'),
                      'tool_calls': [{'name': c['name'], 'arguments': json.dumps(c['args'])} for c in reply.tool_calls],
                      'text': (reply.text if isinstance(reply.text, str) else reply.text())[:300], **extra})
        return reply

    def agent(state: State):
        return {'messages': [call_model(llm_with_tools, state['messages'])],
                'model_calls': state['model_calls'] + 1}

    def finalise(state: State):
        prompt = HumanMessage(FINALISE_PROMPT)
        # The history holds tool calls, so the tools must still be declared; tool_choice='none' turns them off.
        reply = call_model(llm.bind_tools(tools, tool_choice='none'), state['messages'] + [prompt],
                           finalise=True)
        return {'messages': [prompt, reply]}

    def after_agent(state: State) -> str:
        return 'tools' if state['messages'][-1].tool_calls else END

    def after_tools(state: State) -> str:
        return 'agent' if state['model_calls'] < max_steps else 'finalise'

    graph = StateGraph(State)
    graph.add_node('agent', agent)
    graph.add_node('tools', ToolNode(tools, handle_tool_errors=True))
    graph.add_node('finalise', finalise)
    graph.add_edge(START, 'agent')
    graph.add_conditional_edges('agent', after_agent, ['tools', END])
    graph.add_conditional_edges('tools', after_tools, ['agent', 'finalise'])
    graph.add_edge('finalise', END)
    return graph.compile()


def investigate(incident_path: Path, max_steps: int = 15):
    load_dotenv(ROOT / '.env')
    config = load_config()
    llm = ChatOpenAI(model=config.model, base_url=config.base_url, api_key=config.api_key,
                     timeout=config.timeout, max_retries=config.max_retries)
    incident = raw_tools.Incident(incident_path)
    steps = []
    app = build(incident, llm, max_steps, steps)

    started = time.monotonic()
    final = app.invoke({'messages': [SystemMessage(PROMPT.format(system_map=incident.system_map)),
                                     HumanMessage(incident.report)], 'model_calls': 0},
                       {'recursion_limit': 2 * max_steps + 5})
    last = final['messages'][-1]
    return {'incident': incident.path.name, 'backend': config.backend, 'model': config.model,
            'framework': 'langgraph', 'stop_reason': 'max_steps' if steps[-1].get('finalise') else 'answered',
            'total_ms': int((time.monotonic() - started) * 1000),
            'input_tokens': sum(s.get('input_tokens') or 0 for s in steps),
            'output_tokens': sum(s.get('output_tokens') or 0 for s in steps),
            'steps': steps, 'report': last.text if isinstance(last.text, str) else last.text()}


def main():
    incident_path = Path(sys.argv[1])
    trace = investigate(incident_path, int(sys.argv[2]) if len(sys.argv) > 2 else 15)
    for i, s in enumerate(trace['steps'], 1):
        if s['kind'] == 'model':
            calls = ', '.join(f"{c['name']}({c['arguments']})" for c in s['tool_calls']) or 'final answer'
            print(f"{i:>2}. model {s['latency_ms']:>6} ms  {s['input_tokens']}/{s['output_tokens']} tok -> {calls}")
        else:
            print(f"{i:>2}. tool  {s['latency_ms']:>6} ms  {s['name']} {'ok' if s['ok'] else 'ERROR'}"
                  f"  matches={s.get('total_matches')}")
    print(f"\nStopped: {trace['stop_reason']}  {trace['total_ms'] / 1000:.1f}s  "
          f"tokens {trace['input_tokens']}/{trace['output_tokens']}\n\n{trace['report']}")
    out = ROOT / 'traces' / f"spike-langgraph-{incident_path.name}-{time.strftime('%Y%m%d-%H%M%S')}.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(trace, indent=2, ensure_ascii=False))
    print(f'\nTrace saved to {out}')


if __name__ == '__main__':
    main()
