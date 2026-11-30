"""CrewAI spike: Agent + Task + Crew, LLM pointed at subAPI, BaseTool tools.

Two variants:
- "single": one analyst agent with both tools, one task (closest to Tuesday's loop)
- "multi":  a data researcher (with tools) -> a report writer (no tools), sequential,
            to test whether role-based multi-agent collaboration adds value here.

Tracing uses CrewAI's event bus (BaseEventListener). Telemetry and CrewAI cloud
tracing are disabled for this process only.
"""

import json
import os
import time
from typing import Any

for _key, _value in {"CREWAI_DISABLE_TELEMETRY": "true", "OTEL_SDK_DISABLED": "true",
                     "CREWAI_TRACING_ENABLED": "false"}.items():
    os.environ.setdefault(_key, _value)

from crewai import LLM, Agent, Crew, Process, Task  # noqa: E402
from crewai.events import (  # noqa: E402
    BaseEventListener,
    LLMCallCompletedEvent,
    LLMCallFailedEvent,
    LLMCallStartedEvent,
    ToolUsageErrorEvent,
    ToolUsageFinishedEvent,
)
from crewai.llms.providers.openai.completion import OpenAICompletion  # noqa: E402
from crewai.tools import BaseTool  # noqa: E402
from pydantic import BaseModel, Field, PrivateAttr  # noqa: E402

from common import QUESTION, SYSTEM_PROMPT, MutualFundTools, Settings, SpikeTrace, load_settings  # noqa: E402
from tools.definitions import GET_MUTUAL_FUND_NAV, SEARCH_MUTUAL_FUNDS  # noqa: E402


# ---------- tools ----------

class SearchArgs(BaseModel):
    query: str = Field(..., description="Fund name or keyword, e.g. 'HDFC Large Cap'.")


class NavArgs(BaseModel):
    scheme_code: int = Field(..., description="Numeric MFapi.in scheme code, e.g. 102000.")


class SearchMutualFundsTool(BaseTool):
    name: str = "search_mutual_funds"
    description: str = SEARCH_MUTUAL_FUNDS["function"]["description"]
    args_schema: type[BaseModel] = SearchArgs
    _mf: Any = PrivateAttr()

    def __init__(self, mf: MutualFundTools, **kwargs):
        super().__init__(**kwargs)
        self._mf = mf

    def _run(self, query: str) -> str:
        return json.dumps(self._mf.search_mutual_funds(query), ensure_ascii=False)


class GetMutualFundNavTool(BaseTool):
    name: str = "get_mutual_fund_nav"
    description: str = GET_MUTUAL_FUND_NAV["function"]["description"]
    args_schema: type[BaseModel] = NavArgs
    _mf: Any = PrivateAttr()

    def __init__(self, mf: MutualFundTools, **kwargs):
        super().__init__(**kwargs)
        self._mf = mf

    def _run(self, scheme_code: int) -> str:
        return json.dumps(self._mf.get_mutual_fund_nav(scheme_code), ensure_ascii=False)


# ---------- tracing via the CrewAI event bus ----------

_CURRENT: dict[str, Any] = {"trace": None}


def _usage(raw: Any) -> dict | None:
    if not raw:
        return None
    if not isinstance(raw, dict):
        raw = getattr(raw, "model_dump", lambda: vars(raw))()
    return {"prompt_tokens": raw.get("prompt_tokens"), "completion_tokens": raw.get("completion_tokens"),
            "total_tokens": raw.get("total_tokens")}


class TraceListener(BaseEventListener):
    def setup_listeners(self, crewai_event_bus):
        started: dict[str, float] = {}

        @crewai_event_bus.on(LLMCallStartedEvent)
        def on_llm_start(source, event):
            started[event.call_id] = time.perf_counter()

        @crewai_event_bus.on(LLMCallCompletedEvent)
        def on_llm_end(source, event):
            trace = _CURRENT["trace"]
            if trace is None:
                return
            latency = (time.perf_counter() - started.pop(event.call_id, time.perf_counter())) * 1000
            response = event.response
            tools = []
            if isinstance(response, list):  # native tool calls
                tools = [getattr(getattr(tc, "function", None), "name", None) or
                         (tc.get("function", {}).get("name") if isinstance(tc, dict) else str(tc)) for tc in response]
            trace.model_call(latency, _usage(event.usage), tools, agent=event.agent_role,
                             call_type=str(event.call_type))

        @crewai_event_bus.on(LLMCallFailedEvent)
        def on_llm_fail(source, event):
            if _CURRENT["trace"] is not None:
                _CURRENT["trace"].errors.append(f"model error ({event.agent_role}): {event.error}")

        @crewai_event_bus.on(ToolUsageFinishedEvent)
        def on_tool_end(source, event):
            trace = _CURRENT["trace"]
            if trace is None:
                return
            latency = (event.finished_at - event.started_at).total_seconds() * 1000
            output = event.output
            try:
                output = json.loads(output)
            except (TypeError, ValueError):
                pass
            trace.tool_call(event.tool_name, event.tool_args, output, latency)

        @crewai_event_bus.on(ToolUsageErrorEvent)
        def on_tool_error(source, event):
            if _CURRENT["trace"] is not None:
                _CURRENT["trace"].tool_call(event.tool_name, event.tool_args, f"error: {event.error}", None, "error")


_LISTENER = TraceListener()


# ---------- crew ----------

class NonStrictOpenAICompletion(OpenAICompletion):
    """Workaround for subAPI.

    CrewAI's native OpenAI provider hardcodes `"strict": True` on every tool
    definition (llms/providers/openai/completion.py, _convert_tools_for_interference),
    with no setting to turn it off. subAPI rejects strict function calling with
    HTTP 400. This subclass removes the flag; it overrides a private method, so it
    may break on CrewAI upgrades.
    """

    def _convert_tools_for_interference(self, tools):
        converted = super()._convert_tools_for_interference(tools)
        for tool_def in converted:
            tool_def["function"].pop("strict", None)
        return converted


def _llm(settings: Settings, strict_workaround: bool = True) -> LLM:
    if strict_workaround:
        return NonStrictOpenAICompletion(
            model=settings.openai_model,
            base_url=settings.openai_base_url,
            api_key=settings.openai_api_key,
            timeout=settings.llm_timeout_seconds,
            max_retries=settings.llm_max_retries,
        )
    return LLM(
        model=f"openai/{settings.openai_model}",
        base_url=settings.openai_base_url,
        api_key=settings.openai_api_key,
        timeout=settings.llm_timeout_seconds,
        max_retries=settings.llm_max_retries,
    )


def _build_crew(question: str, settings: Settings, max_model_calls: int, variant: str) -> Crew:
    llm = _llm(settings)
    mf = MutualFundTools(settings)
    tools = [SearchMutualFundsTool(mf), GetMutualFundNavTool(mf)]

    if variant == "single":
        analyst = Agent(
            role="Mutual fund research analyst",
            goal="Answer questions about Indian mutual funds using only data returned by the tools.",
            backstory=SYSTEM_PROMPT,
            tools=tools, llm=llm, max_iter=max_model_calls, allow_delegation=False, verbose=False,
        )
        task = Task(
            description=question,
            expected_output="A concise answer grounded in tool results. When reporting a NAV, include the "
                            "scheme name, scheme code, NAV, NAV date and the source (MFapi.in).",
            agent=analyst,
        )
        return Crew(agents=[analyst], tasks=[task], process=Process.sequential, verbose=False)

    researcher = Agent(
        role="Mutual fund data researcher",
        goal="Collect exact scheme codes, NAVs and NAV dates from the tools. Never invent data.",
        backstory=SYSTEM_PROMPT,
        tools=tools, llm=llm, max_iter=max_model_calls, allow_delegation=False, verbose=False,
    )
    writer = Agent(
        role="Investment research writer",
        goal="Write a clear answer for the user using only the researcher's data.",
        backstory="You turn raw fund data into a short, accurate answer. You never add numbers that "
                  "are not in the data you were given, and you do not give investment advice.",
        tools=[], llm=llm, max_iter=max_model_calls, allow_delegation=False, verbose=False,
    )
    research = Task(
        description=f"Collect the data needed to answer: {question}\nReturn scheme names, scheme codes, "
                    "NAVs and NAV dates exactly as returned by the tools, or state clearly what was not found.",
        expected_output="Raw fund data copied exactly from tool results.",
        agent=researcher,
    )
    write = Task(
        description=f"Write the final answer to the user's question: {question}",
        expected_output="A concise answer with NAV, NAV date and source (MFapi.in), using only the research data.",
        agent=writer, context=[research],
    )
    return Crew(agents=[researcher, writer], tasks=[research, write], process=Process.sequential, verbose=False)


def run(question: str = QUESTION, max_model_calls: int = 5, settings: Settings | None = None,
        variant: str = "single") -> SpikeTrace:
    settings = settings or load_settings()
    trace = SpikeTrace(f"crewai-{variant}", question, settings.openai_model)
    _CURRENT["trace"] = trace
    try:
        crew = _build_crew(question, settings, max_model_calls, variant)
        output = crew.kickoff()
        time.sleep(0.5)  # let the event bus flush handlers that run on worker threads
        metrics = getattr(crew, "usage_metrics", None)
        if metrics is not None:
            trace.notes.append(f"crew.usage_metrics: {metrics.model_dump() if hasattr(metrics, 'model_dump') else metrics}")
        answer = output.raw
        return trace.finish("completed" if answer and answer.strip() else "empty_response", answer)
    except Exception as exc:
        trace.errors.append(f"{type(exc).__name__}: {str(exc)[:500]}")
        return trace.finish("crashed", None)
    finally:
        _CURRENT["trace"] = None


def invoke_tool_layer(name: str, args: dict, settings: Settings | None = None) -> str:
    """Call the CrewAI tool's public run() with the given arguments.

    BaseTool.run() raises on validation errors. Inside the agent loop, CrewAI's
    executor (agents/agent_executor.py, _execute_single_native_tool_call) catches
    that exception and sends "Error executing tool: <error>" back to the model,
    so the output below mirrors what the model would receive.
    """
    mf = MutualFundTools(settings or load_settings())
    tools = {t.name: t for t in (SearchMutualFundsTool(mf), GetMutualFundNavTool(mf))}
    if name not in tools:
        return f"no such tool: {name}"
    try:
        return f"returned to model: {tools[name].run(**args)}"
    except Exception as exc:
        first_line = str(exc).splitlines()[0]
        return f"returned to model (agent loop catches): Error executing tool: {first_line}"
