"""The baseline gathering agent, built on Pydantic AI.

This is the baseline, not the target design: the model decides what to
search for and what to keep. Nothing is scored.

A run is two agents on one conversation, the only design that worked on the
local model (see DECISIONS.md, "Framework choice"):

1. The gatherer has the two mail tools and answers in plain text. We step
   it ourselves with `agent.iter()`, so the stopping rule is our code.
2. The writer has no tools and must answer in the brief's JSON schema. It
   always gets the last model call, so every run ends with a brief.

The framework's request limit and timeout stay on as backstops.
"""

import json
import threading
import time
from typing import Annotated, Any

import pydantic
import pydantic_ai
from pydantic_ai import exceptions
from pydantic_ai import messages as pai_messages
from pydantic_ai.models import ollama as ollama_models
from pydantic_ai.models import test as test_models
from pydantic_ai.providers import ollama as ollama_providers

from utility_driven_rag_agent.gathering.application import gathering_service
from utility_driven_rag_agent.gathering.domain import briefs
from utility_driven_rag_agent.gathering.domain import mail
from utility_driven_rag_agent.gathering.domain import traces
from utility_driven_rag_agent.gathering.infrastructure import jsonl_mailbox

FAKE_MODEL_NAME = "test (FAKE MODEL, no network)"
AGENT_NAME = "baseline"

GATHER_OUTPUT_TOKENS = 800
WRITE_OUTPUT_TOKENS = 1500
# Requests past the step limit that a retry may still use before a hard stop.
RETRY_HEADROOM = 2
# Past this share of the time limit, gathering stops and the brief is written.
GATHER_TIME_SHARE = 0.75
QUOTED_CHARS = 1500

SYSTEM = """\
You prepare an evidence brief for the owner of a mailbox ({owner}). You are \
given one new message, the trigger. Find what in the owner's EARLIER mail \
must be known to handle it, and nothing more.

Decide first whether anything is needed. A trigger that only acknowledges, \
thanks, approves or confirms receipt, and that asks nothing and states no \
new figure, date or commitment, needs nothing: call no tools and write \
EVIDENCE: none. Background on its topic is not a need. Search only when \
handling the trigger depends on a fact from earlier mail.

Tools: search_mail finds earlier mail by keyword. get_thread reads one \
thread. Both only see mail sent before the trigger.

Rules:
- Gather only what is needed. If the trigger needs nothing from earlier \
mail, call no tools and say so.
- Try different keywords: people, companies, contract numbers, amounts.
- Cite only message ids (m-...) that a tool returned. Never invent an id.
- If the mail does not hold the answer, say so under GAPS. Do not guess.
- Stop when another search is unlikely to change the brief.

When done, reply with the brief only, in this layout:
SITUATION: one or two sentences.
EVIDENCE:
- m-xxxxxxxxxx: the fact, and why it matters.
(one line per item, or the word none)
GAPS: what is needed but was not found, or none."""

_BRIEF_AS_DATA = (
    "Give the brief as data. situation: one or two sentences. evidence: one "
    "item per fact from earlier mail, most valuable first. Each item has "
    "the claim, why it matters, a label (observed: the message itself "
    "shows it. stated: someone says it in a message. inferred: your own "
    "conclusion), a status (superseded if a later message replaced it, "
    "otherwise active) and the ids of the messages it comes from. Keep a "
    "superseded item and list it next to the item that replaced it. "
    "conflicts: compare each figure, date and term in the trigger with the "
    "evidence. Where the trigger and an earlier message, or two earlier "
    "messages, give different values for the same thing, list it here "
    "with both values and the message ids. Do not decide which value is "
    "right. gaps: what is "
    "needed but was not found. uncertain: what the evidence does not "
    "settle. Use an empty list where there is nothing. Cite only message "
    "ids (m-...) that a tool returned, never the trigger's own id. Do not "
    "write a reply or advice."
)
_WRITE: dict[briefs.StopReason, str] = {
    briefs.StopReason.FINISHED: f"Gathering is done. {_BRIEF_AS_DATA}",
    briefs.StopReason.MAX_STEPS: (
        f"You are out of steps. Do not call tools. {_BRIEF_AS_DATA}"
    ),
    briefs.StopReason.TIME_LIMIT: (
        f"You are out of time. Do not call tools. {_BRIEF_AS_DATA}"
    ),
}


def write_instruction(stop: briefs.StopReason) -> str:
    """What the brief writer is told.

    The utility agent's writer uses the same words, so the two agents
    differ in what they gather, not in how the brief is asked for.
    """
    return _WRITE.get(stop, _WRITE[briefs.StopReason.FINISHED])


_FAKE_BRIEF = {
    "situation": "From the fake model. Nothing was read.",
    "evidence": [],
    "conflicts": [],
    "gaps": ["The fake model reads nothing."],
    "uncertain": [],
}


def build_models(llm_model: str, ollama_base_url: str) -> tuple[Any, Any, str]:
    """Builds the models for a run from the `LLM_MODEL` setting.

    Args:
        llm_model: "test" for the fake model, `ollama:<name>` for a local
            model, or any other Pydantic AI `provider:model` string.
        ollama_base_url: Ollama's OpenAI-compatible address, ending in /v1.

    Returns:
        The gathering model, the writing model, and the name to report.
    """
    if llm_model == "test":
        # No network. The gatherer calls search_mail once, then stops.
        gather = test_models.TestModel(
            call_tools=["search_mail"], custom_output_text="Gathering done."
        )
        # The fake only accepts a JSON schema if its profile says so.
        write = test_models.TestModel(
            custom_output_text=json.dumps(_FAKE_BRIEF),
            profile=pydantic_ai.ModelProfile(supports_json_schema_output=True),
        )
        return gather, write, FAKE_MODEL_NAME
    if llm_model.startswith("ollama:"):
        name = llm_model.removeprefix("ollama:")
        model = ollama_models.OllamaModel(
            name,
            provider=ollama_providers.OllamaProvider(
                base_url=ollama_base_url.rstrip("/")
            ),
        )
        return model, model, name
    return llm_model, llm_model, llm_model


class _Recorder:
    """Collects the steps of one run, and the ids the tools handed over.

    Every step is also reported as an event, when it starts and when it
    ends, to the sink if there is one.
    """

    def __init__(
        self, sink: gathering_service.EventSink | None, started: float
    ) -> None:
        self.steps: list[traces.TraceStep] = []
        self.returned: dict[str, None] = {}
        self.events: list[traces.RunEvent] = []
        self._sink = sink
        self._started = started
        # Tools run in worker threads, and two may finish at once.
        self._lock = threading.Lock()

    def _emit(
        self,
        kind: traces.EventKind,
        name: str,
        step: traces.TraceStep | None = None,
    ) -> None:
        with self._lock:
            event = traces.RunEvent(
                seq=len(self.events),
                at_seconds=round(time.perf_counter() - self._started, 3),
                agent=AGENT_NAME,
                kind=kind,
                name=name,
                step=step,
            )
            self.events.append(event)
            if self._sink is not None:
                self._sink.emit(event)

    def _done(self, step: traces.TraceStep) -> None:
        self.steps.append(step)
        self._emit(traces.EventKind.STEP, step.name, step)

    def starting(self, name: str) -> None:
        """Reports that a model call or a tool call is about to run."""
        self._emit(traces.EventKind.STEP_STARTED, name)

    def model(
        self, name: str, latency: float, usage: Any, result: dict[str, Any]
    ) -> None:
        self._done(
            traces.TraceStep(
                kind=traces.StepKind.MODEL,
                name=name,
                latency_seconds=round(latency, 3),
                input_tokens=usage.input_tokens or 0,
                output_tokens=usage.output_tokens or 0,
                result=result,
            )
        )

    def tool(
        self,
        name: str,
        arguments: dict[str, Any],
        result: dict[str, Any],
        started: float,
    ) -> None:
        for item in result.get("results", result.get("messages", [])):
            self.returned[item["id"]] = None
        self._done(
            traces.TraceStep(
                kind=traces.StepKind.TOOL,
                name=name,
                latency_seconds=round(time.perf_counter() - started, 3),
                arguments=arguments,
                result=result,
            )
        )

    def sent_back(self, request: Any) -> None:
        """Records tool calls the framework refused and returned."""
        for part in request.parts:
            if isinstance(part, pai_messages.RetryPromptPart):
                self._done(
                    traces.TraceStep(
                        kind=traces.StepKind.TOOL,
                        name=part.tool_name or "output",
                        latency_seconds=0.0,
                        result={"error": part.model_response()},
                        note="rejected and sent back to the model",
                    )
                )


def _reply(response: pai_messages.ModelResponse) -> dict[str, Any]:
    """A model reply as the trace keeps it: its text and its tool calls."""
    text: list[str] = []
    calls: list[dict[str, Any]] = []
    for part in response.parts:
        if isinstance(part, pai_messages.TextPart):
            text.append(part.content)
        elif isinstance(part, pai_messages.ToolCallPart):
            calls.append(
                {"tool": part.tool_name, "arguments": part.args_as_dict()}
            )
    return {
        "text": "\n".join(text),
        "tool_calls": calls,
        "finish_reason": str(response.finish_reason),
    }


def trigger_text(request: gathering_service.RunRequest) -> str:
    """The first user message: the trigger, and the goal if there is one."""
    message: mail.Message | None = request.trigger_message
    if message is None:
        text = f"TRIGGER:\n{request.trigger}"
    else:
        text = (
            f"TRIGGER MESSAGE (id {message.id}, sent {message.sent_at})\n"
            f"From: {message.sender}\n"
            f"To: {', '.join(message.to[:5])}\n"
            f"Cc: {', '.join(message.cc[:5])}\n"
            f"Subject: {message.subject}\n\n"
            f"{message.body}"
        )
        if message.quoted:
            quoted = message.quoted[:QUOTED_CHARS]
            text += f"\n\n[text it quotes or forwards]\n{quoted}"
    if request.goal:
        text += f"\n\nGOAL: {request.goal}"
    return text


class PydanticAIGatherer:
    """Gathers with tools, then writes a typed brief.

    Implements `gathering_service.GatheringAgent`.
    """

    def __init__(
        self,
        mailbox: jsonl_mailbox.JsonlMailbox,
        *,
        gather_model: Any,
        write_model: Any,
        model_name: str,
        owner: str,
        events: gathering_service.EventSink | None = None,
    ) -> None:
        """Initializes the agent.

        Args:
            mailbox: The mail the tools search.
            gather_model: The model for the tool-using calls.
            write_model: The model for the call that writes the brief.
            model_name: The name reported in run facts.
            owner: The mailbox owner's address, for the prompt.
            events: Where each step is reported while a run goes on. An
                agent with a sink serves one run at a time.
        """
        self._mailbox = mailbox
        self._gather_model = gather_model
        self._write_model = write_model
        self._model_name = model_name
        self._owner = owner
        self._events = events

    def _settings(self, max_tokens: int) -> Any:
        # Thinking off: on this model it costs about 300 tokens per call.
        return {
            "temperature": 0,
            "seed": 0,
            "max_tokens": max_tokens,
            "thinking": False,
        }

    def _gatherer(
        self, recorder: _Recorder, as_of: str | None
    ) -> pydantic_ai.Agent[None, str]:
        """Builds the tool-using agent for one run."""
        mailbox = self._mailbox

        def search_mail(
            query: Annotated[str, pydantic.Field(min_length=1)],
            limit: Annotated[int, pydantic.Field(ge=1, le=8)] = 5,
        ) -> dict[str, Any]:
            """Keyword search over the mailbox owner's earlier mail.

            Returns the best matches: id, thread_id, date, sender, subject
            and a short snippet.

            Args:
                query: Keywords, such as names, companies, contract numbers
                    or amounts.
                limit: How many results, 1 to 8.
            """
            started = time.perf_counter()
            recorder.starting("search_mail")
            result = mailbox.search(query, limit, as_of)
            recorder.tool(
                "search_mail", {"query": query, "limit": limit}, result, started
            )
            return result

        def get_thread(thread_id: str) -> dict[str, Any]:
            """Read the messages of one thread, oldest first.

            Args:
                thread_id: A thread_id that search_mail returned. Looks like
                    t-815342f855.
            """
            started = time.perf_counter()
            recorder.starting("get_thread")
            result = mailbox.thread(thread_id, as_of)
            if "error" in result:
                # The framework hands this text back to the model.
                raise pydantic_ai.ModelRetry(
                    f"{result['error']}. {result['hint']}"
                )
            recorder.tool(
                "get_thread", {"thread_id": thread_id}, result, started
            )
            return result

        return pydantic_ai.Agent(
            self._gather_model,
            output_type=str,
            system_prompt=SYSTEM.format(owner=self._owner),
            tools=[search_mail, get_thread],
            model_settings=self._settings(GATHER_OUTPUT_TOKENS),
            retries=2,
        )

    def _writer(self) -> pydantic_ai.Agent[None, briefs.Brief]:
        """Builds the brief writer: no tools, output held to the schema."""
        return pydantic_ai.Agent(
            self._write_model,
            output_type=pydantic_ai.NativeOutput(briefs.Brief),
            model_settings=self._settings(WRITE_OUTPUT_TOKENS),
            retries=2,
        )

    async def gather(
        self, request: gathering_service.RunRequest
    ) -> gathering_service.RunOutcome:
        """Runs one trigger inside the request's limits.

        Never raises for a run that ends early: a model failure, the
        request limit or the time limit all give a brief that says so.
        """
        limit = request.time_limit_seconds
        started = time.perf_counter()
        recorder = _Recorder(self._events, started)
        brief: briefs.Brief | None = None
        stop = briefs.StopReason.ERROR
        detail = ""
        try:
            history, stop = await self._gather(request, recorder, started)
            sent = time.perf_counter()
            recorder.starting("writer")
            written = await self._writer().run(
                _WRITE[stop],
                message_history=history,
                usage_limits=pydantic_ai.UsageLimits(
                    request_limit=1 + RETRY_HEADROOM
                ),
                timeout=max(limit - (sent - started), 1.0),
            )
            recorder.model(
                "writer",
                time.perf_counter() - sent,
                written.usage,
                {"text": written.output.model_dump_json(), "tool_calls": []},
            )
            brief = written.output
        except TimeoutError as problem:
            stop = briefs.StopReason.TIME_LIMIT
            detail = f"{type(problem).__name__}: {problem}"
        except exceptions.AgentRunError as problem:
            stop = briefs.StopReason.ERROR
            detail = f"{type(problem).__name__}: {problem}"
        if brief is None:
            brief = briefs.Brief(
                situation=(
                    f"The run stopped before a brief was written "
                    f"({stop.value}). {detail}"
                ),
                evidence=[],
                conflicts=[],
                gaps=["No brief was written, so nothing here was checked."],
                uncertain=[],
            )
        return gathering_service.RunOutcome(
            brief=brief,
            stop_reason=stop,
            stop_detail=detail,
            model=self._model_name,
            steps=recorder.steps,
            returned_ids=list(recorder.returned),
            seconds=round(time.perf_counter() - started, 3),
            events=recorder.events,
        )

    async def _gather(
        self,
        request: gathering_service.RunRequest,
        recorder: _Recorder,
        started: float,
    ) -> tuple[list[Any], briefs.StopReason]:
        """Steps the gatherer and returns its messages and why it stopped.

        The stopping rule is here. A node arrives before it runs. Before
        the model request that would be the last allowed call, or once most
        of the time is used, we leave and give that call to the writer.
        """
        limit = request.time_limit_seconds
        agent = self._gatherer(recorder, request.as_of)
        model_calls = 0
        async with agent.iter(
            trigger_text(request),
            usage_limits=pydantic_ai.UsageLimits(
                request_limit=request.max_steps + RETRY_HEADROOM
            ),
            timeout=limit,
        ) as agent_run:
            mark = time.perf_counter()
            async for node in agent_run:
                now = time.perf_counter()
                if pydantic_ai.Agent.is_model_request_node(node):
                    recorder.sent_back(node.request)
                    forced: briefs.StopReason | None = None
                    if model_calls >= request.max_steps - 1:
                        forced = briefs.StopReason.MAX_STEPS
                    elif now - started > GATHER_TIME_SHARE * limit:
                        forced = briefs.StopReason.TIME_LIMIT
                    if forced is not None:
                        history: list[Any] = list(agent_run.all_messages())
                        if not any(m is node.request for m in history):
                            history.append(node.request)
                        return history, forced
                    model_calls += 1
                    recorder.starting("gatherer")
                elif pydantic_ai.Agent.is_call_tools_node(node):
                    response = node.model_response
                    recorder.model(
                        "gatherer", now - mark, response.usage, _reply(response)
                    )
                mark = now
            return list(agent_run.all_messages()), briefs.StopReason.FINISHED
