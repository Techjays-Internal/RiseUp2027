"""Forkcast as a text agent: the same tools and rules as the live voice agent, on ADK's
Runner.run_async (request/response, not live), so it runs from a terminal.

    result = await run_conversation(["I had two boiled eggs ...", "Yes, log it."])

Which model answers:
- no GEMINI_API_KEY, or offline=True: OfflineModel, an ADK BaseLlm that wraps
  forkcast.offline_planner.plan (a rule-based stand-in, not a language model). FoodData Central is
  then served from the recorded searches (forkcast.sandbox), so nothing needs a key or a network.
- with a key: a Gemini text model through ADK (default gemini-3.5-flash-lite), and by default the
  real FoodData Central API.

Either way the conversation runs for a throwaway user in a temporary database, with the
production tools from forkcast.tools, and every model call, tool call and tool result is written
to the trace (latency for each, tokens from the model's usage_metadata when it reports them).
Model calls and tool calls are traced from ADK's before/after callbacks, which see every request
and response whatever the model class is.
"""

import logging
import re
import time
from collections.abc import AsyncGenerator, Callable
from dataclasses import dataclass, field
from functools import cache

from google.adk.agents import Agent
from google.adk.models.base_llm import BaseLlm
from google.adk.models.google_llm import Gemini
from google.adk.models.llm_request import LlmRequest
from google.adk.models.llm_response import LlmResponse
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types

from forkcast.agent import INSTRUCTION, profile_context, today_context
from forkcast.budget import RunBudget
from forkcast.clock import Clock
from forkcast.offline_planner import plan
from forkcast.pricing import cost_usd
from forkcast.sandbox import Sandbox, ToolCall, Turn
from forkcast.trace import Tracer, summarize_result, tokens_from_usage

TEXT_MODEL = "gemini-3.5-flash-lite"
MODEL_TIMEOUT_MS = 30_000  # per HTTP attempt; TEXT_RETRY retries a timeout with backoff
TEXT_RETRY = types.HttpRetryOptions(
    attempts=3,
    initial_delay=1.0,
    max_delay=8.0,
    exp_base=2.0,
    jitter=1.0,
    http_status_codes=[408, 429, 500, 502, 503, 504],
)
# ADK warns on every offline call that the stand-in reports no token usage; the trace says so already.
logging.getLogger("google_adk.google.adk.telemetry._metrics").setLevel(logging.ERROR)


class _NoStack(logging.Filter):
    """Keeps ADK's one-line error message but drops its stack trace: when a model call fails, the
    text agent ends the turn with a fixed reply and logs the failure itself, in one line."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.exc_info, record.exc_text, record.stack_info = None, None, None
        return True


for _name in ("google_adk.google.adk.workflow._node_runner", "google_adk.google.adk.runners"):
    logging.getLogger(_name).addFilter(_NoStack())
APP_NAME = "forkcast-text"
ADK_USER = "text-user"  # ADK's session key only; the store user id never leaves the sandbox
TEXT_PREAMBLE = (
    "This is a text chat. Keep every reply to at most two short sentences, and ask one question at a time."
)
# The sections of the live instruction a text chat keeps, in order. The voice preamble, getting to
# know a new user (the CLI's user is a throwaway), the camera and re-estimating are left out.
_KEEP = (
    "Learning as you go",
    "Pricing a plate (seen on camera or described by voice)",
    "Water and the day so far",
    "Safety",
)


@cache
def text_rules() -> str:
    """The live agent's rules for a text chat, taken from forkcast.agent.INSTRUCTION section by
    section, so a rule changed there changes here too."""
    sections = INSTRUCTION.strip().split("\n\n")
    by_head = {s.splitlines()[0]: s for s in sections}
    missing = [h for h in _KEEP if h not in by_head]
    if missing:
        raise RuntimeError(f"forkcast.agent.INSTRUCTION has no section {missing}: update textmode._KEEP")
    kept = [by_head[h] for h in _KEEP]
    kept[1] = kept[1].replace(_KEEP[1], "Pricing a plate", 1)
    return "\n\n".join([sections[0], TEXT_PREAMBLE, *kept]) + "\n"


def text_instruction(store, clock: Clock, user_id: str) -> str:
    """Rules, the user's profile and notes, and today's log, as they stand when it is built (once a
    conversation: see TextSession._instruction)."""
    profile = profile_context(store.get_profile(user_id), store.memories(user_id))
    profile = "\n".join(line for line in profile.splitlines() if not line.startswith("This is a new user"))
    return "\n".join([text_rules(), profile, today_context(store, clock, user_id)])


def contents_to_messages(contents: list[types.Content]) -> list[dict]:
    """ADK's request contents as the planner's messages (see forkcast.offline_planner)."""
    out: list[dict] = []
    for content in contents:
        for part in content.parts or []:
            if part.function_call:
                fc = part.function_call
                out.append({"role": "tool_call", "name": fc.name, "args": dict(fc.args or {})})
            elif part.function_response:
                fr = part.function_response
                out.append({"role": "tool_result", "name": fr.name, "result": fr.response or {}})
            elif part.text and not part.thought:
                role = "assistant" if content.role == "model" else "user"
                if out and out[-1]["role"] == role and "text" in out[-1]:
                    out[-1]["text"] += part.text
                else:
                    out.append({"role": role, "text": part.text})
    return out


KEEP_TURNS = 6  # user turns a model call sees in full; older ones become a short summary
MAX_MODEL_CALLS_PER_TURN = 8  # with 6 tool calls a turn, enough to call them and answer
STEP_LIMIT_REPLY = "I've reached my step limit for this message, so I'll stop here. Please ask again."
MODEL_ERROR_REPLY = (
    "Sorry, I couldn't reach the model just now, so I stopped there. Please try again in a moment."
)
log = logging.getLogger(__name__)


def _is_user_turn(content: types.Content) -> bool:
    return content.role == "user" and any(p.text and not p.thought for p in content.parts or [])


def trim_history(contents: list[types.Content], keep_turns: int = KEEP_TURNS) -> list[types.Content]:
    """The conversation with only the last `keep_turns` user turns in full.

    Older turns are cut at a user-turn boundary, so every function call keeps its response, and
    replaced by one note that lists what their tools did (from forkcast.trace.summarize_result).
    The summary note keeps what older tools did, and get_today_summary returns today's whole log,
    so nothing the model needs is lost with them.
    """
    starts = [i for i, c in enumerate(contents) if _is_user_turn(c)]
    if len(starts) <= keep_turns:
        return contents
    cut = starts[-keep_turns]
    done = [
        f"- {p.function_response.name}: "
        + summarize_result(p.function_response.name, p.function_response.response or {})
        for c in contents[:cut]
        for p in c.parts or []
        if p.function_response
    ]
    note = "[app] Earlier turns were left out to keep this chat short."
    if done:
        note += " What their tools did:\n" + "\n".join(done[-10:])
    first = contents[cut]
    merged = types.Content(role="user", parts=[types.Part(text=note), *(first.parts or [])])
    return [merged, *contents[cut + 1 :]]


_LOCAL_TIME = re.compile(r"Current local time: \w+ (\d{2}):\d{2}")


def _hour(llm_request: LlmRequest) -> int | None:
    """The local hour from the instruction's "Current local time" line, or None."""
    config = llm_request.config
    m = _LOCAL_TIME.search(str(config.system_instruction or "")) if config else None
    return int(m.group(1)) if m else None


class OfflineModel(BaseLlm):
    """The offline planner behind ADK's model interface: one function call or one text reply per
    call, never a calorie number of its own. Reports no token usage (there are no tokens). It
    reads the local hour from the instruction, as the model does, to label meals."""

    model: str = "offline-planner"

    async def generate_content_async(
        self, llm_request: LlmRequest, stream: bool = False
    ) -> AsyncGenerator[LlmResponse, None]:
        step = plan(contents_to_messages(llm_request.contents), hour=_hour(llm_request))
        tools = llm_request.tools_dict  # empty when called without an agent (the unit tests)
        if "tool" in step and tools and step["tool"] not in tools:
            step = {"text": f"Sorry, I can't do that right now: I have no {step['tool']} tool."}
        if "tool" in step:
            part = types.Part(function_call=types.FunctionCall(name=step["tool"], args=step["args"]))
        else:
            part = types.Part(text=step["text"])
        yield LlmResponse(content=types.Content(role="model", parts=[part]))


class DownModel(BaseLlm):
    """The model API unreachable on purpose (the "model-down" fault)."""

    model: str = "model-down"

    async def generate_content_async(
        self, llm_request: LlmRequest, stream: bool = False
    ) -> AsyncGenerator[LlmResponse, None]:
        raise ConnectionError("simulated: the model API is unreachable")
        yield  # pragma: no cover (makes this an async generator)


def choose_model(*, offline: bool, model: str, api_key: str | None) -> tuple[BaseLlm, str]:
    """(the model, how to name it to the user)."""
    if not api_key:
        return OfflineModel(), "offline planner (no API key)"
    if offline:
        return OfflineModel(), "offline planner (--offline)"
    # explicit key, so a stray GOOGLE_API_KEY in the environment can't override it; HTTP retries
    # with exponential backoff and jitter on 408, 429 and 5xx (the google-genai client does them)
    return Gemini(model=model, client_kwargs={"api_key": api_key}, retry_options=TEXT_RETRY), model


def _ms(since: float) -> float:
    return (time.perf_counter() - since) * 1000


class TextSession:
    """One ADK session for the sandbox user; send() runs one user turn and returns what happened."""

    def __init__(self, box: Sandbox, model: BaseLlm, tracer: Tracer, instruction: str | None = None):
        self.box, self.model, self.tracer = box, model, tracer
        self._turn = 0
        self._model_calls = 0
        self._model_t0 = 0.0
        self._tool_t0: dict[str | None, float] = {}
        self._session_id: str | None = None
        self._instruction_text: str | None = None
        agent = Agent(
            name="forkcast",
            model=model,
            # a bare instruction in place of the rules is a weakened agent for the evals (EVALS.md)
            instruction=instruction if instruction is not None else self._instruction,
            tools=box.tools,
            before_model_callback=self._before_model,
            after_model_callback=self._after_model,
            before_tool_callback=self._before_tool,
            after_tool_callback=self._after_tool,
        )
        self.sessions = InMemorySessionService()
        self.runner = Runner(app_name=APP_NAME, agent=agent, session_service=self.sessions)

    def _instruction(self, _ctx) -> str:
        """Built once, at the conversation's first model call, as the live agent's instruction is
        once per session (ADK 2.16): a note saved or a meal logged later reaches the model through
        tool results, so a note saved a moment ago never reads as one it already had."""
        if self._instruction_text is None:
            self._instruction_text = text_instruction(self.box.store, self.box.clock, self.box.user_id)
        return self._instruction_text

    # --- tracing, from ADK's callbacks (each returns None: observe, never change) -------------

    def _cost_limit_reply(self) -> str:
        cap = self.box.budget.session_cost_usd
        return f"This session reached its cost limit (${cap:.2f}). Please start a new one."

    def _before_model(self, callback_context, llm_request):
        if self.box.budget_meter.session_over() == "cost":
            # stop cleanly mid-turn too: this answer replaces the model call
            reply = self._cost_limit_reply()
            self.tracer.step("model_call", turn=self._turn, model="cost-limit", cost_usd=0.0, text=reply)
            return LlmResponse(content=types.Content(role="model", parts=[types.Part(text=reply)]))
        self._model_calls += 1
        if self._model_calls > MAX_MODEL_CALLS_PER_TURN:
            # stop cleanly: this answer replaces the model call
            self.tracer.step(
                "model_call", turn=self._turn, model="step-limit", cost_usd=0.0, text=STEP_LIMIT_REPLY
            )
            return LlmResponse(content=types.Content(role="model", parts=[types.Part(text=STEP_LIMIT_REPLY)]))
        before = sum(1 for c in llm_request.contents if _is_user_turn(c))
        llm_request.contents = trim_history(llm_request.contents)
        self._trimmed = before - sum(1 for c in llm_request.contents if _is_user_turn(c))
        if llm_request.config is not None:  # ADK sends these options with the request
            options = llm_request.config.http_options or types.HttpOptions()
            options.timeout = MODEL_TIMEOUT_MS
            llm_request.config.http_options = options
        self._model_t0 = time.perf_counter()

    def _after_model(self, callback_context, llm_response):
        parts = (llm_response.content.parts if llm_response.content else None) or []
        text = "".join(p.text for p in parts if p.text and not p.thought)
        tokens = tokens_from_usage(llm_response.usage_metadata)
        cost = cost_usd(self.model.model, tokens)
        self.box.budget_meter.add_cost(cost)
        self.tracer.step(
            "model_call",
            turn=self._turn,
            model=self.model.model,
            latency_ms=_ms(self._model_t0),
            tokens=tokens,
            cost_usd=cost,
            tool_calls=[p.function_call.name for p in parts if p.function_call],
            text=text or None,
            # user turns left out of this call's context (older ones summarised; see trim_history)
            **({"context_trimmed": self._trimmed} if getattr(self, "_trimmed", 0) else {}),
        )

    def _before_tool(self, tool, args, tool_context):
        self._tool_t0[tool_context.function_call_id] = time.perf_counter()
        self.tracer.step("tool_call", turn=self._turn, name=tool.name, args=args)

    def _after_tool(self, tool, args, tool_context, tool_response):
        t0 = self._tool_t0.pop(tool_context.function_call_id, time.perf_counter())
        self.tracer.step(
            "tool_result",
            turn=self._turn,
            name=tool.name,
            latency_ms=_ms(t0),
            result_summary=summarize_result(tool.name, tool_response),
            result=tool_response,
        )

    # --- one turn -------------------------------------------------------------------------------

    async def send(self, text: str) -> Turn:
        self.box.loop_guard.new_turn()
        self.box.budget_meter.new_turn()
        self._model_calls = 0
        if self.box.budget_meter.session_over() == "cost":
            turn = Turn(user=text, reply=self._cost_limit_reply())
            self.tracer.step("final", turn=self._turn + 1, user=text, text=turn.reply, latency_ms=0.0)
            return turn
        if self._session_id is None:
            session = await self.sessions.create_session(app_name=APP_NAME, user_id=ADK_USER)
            self._session_id = session.id
        self._turn += 1
        turn, by_id, said = Turn(user=text), {}, []
        t0 = time.perf_counter()
        message = types.Content(role="user", parts=[types.Part(text=text)])
        error = None
        try:
            async for event in self.runner.run_async(
                user_id=ADK_USER, session_id=self._session_id, new_message=message
            ):
                for part in (event.content.parts if event.content else None) or []:
                    if part.function_call:
                        call = ToolCall(part.function_call.name, dict(part.function_call.args or {}))
                        turn.calls.append(call)
                        by_id[part.function_call.id] = call
                    elif part.function_response:
                        fr = part.function_response
                        call = by_id.get(fr.id) or next(
                            (c for c in turn.calls if c.name == fr.name and c.result is None), None
                        )
                        if call is not None:
                            call.result = fr.response
                    elif part.text and not part.thought:
                        said.append(part.text.strip())
        except Exception as e:  # the model call failed even after its retries: end the turn honestly
            error = type(e).__name__
            log.warning("text agent: model call failed (%s); the turn ends with a fixed reply", error)
        turn.reply = MODEL_ERROR_REPLY if error else " ".join(s for s in said if s)
        extra = {"error": error} if error else {}
        self.tracer.step("final", turn=self._turn, user=text, text=turn.reply, latency_ms=_ms(t0), **extra)
        return turn


@dataclass
class RunResult:
    model: str  # how the model was named to the user
    trace: str  # where the trace went
    fdc: str  # where FoodData Central answers came from
    turns: list[Turn] = field(default_factory=list)
    summary: dict | None = None  # the trace's summary line: calls, tokens, cost_usd, latency_ms


async def run_conversation(
    turns: list[str],
    *,
    offline: bool = False,
    model: str = TEXT_MODEL,
    api_key: str | None = None,
    tracer: Tracer | None = None,
    clock: Clock | None = None,
    fdc: str | None = None,
    fdc_api_key: str = "DEMO_KEY",
    fault: str | None = None,
    budget: RunBudget | None = None,
    on_turn: Callable[[Turn], None] | None = None,
    disable_tools: tuple[str, ...] = (),
    instruction: str | None = None,
) -> RunResult:
    """Run the turns as one conversation for a throwaway user in a temporary database.

    fdc is "fixtures" (recorded searches) or "live" (the API); by default fixtures for the offline
    planner and live for Gemini. fault breaks FoodData Central on purpose (see
    forkcast.sandbox.FAULTS), for the harness tests and the golden set. disable_tools and
    instruction weaken the agent on purpose (a tool taken away, the rules replaced by a bare
    instruction), to check that the evals notice.
    """
    llm, label = choose_model(offline=offline, model=model, api_key=api_key)
    if fault == "model-down":
        llm, label = DownModel(), "model-down (fault: the model API is unreachable)"
    if fdc is None:
        fdc = "fixtures" if isinstance(llm, OfflineModel) else "live"
    tracer = tracer or Tracer(None, clock=clock)
    async with Sandbox(
        clock=clock, fdc=fdc, fdc_api_key=fdc_api_key, fault=fault, budget=budget, disable_tools=disable_tools
    ) as box:
        session = TextSession(box, llm, tracer, instruction=instruction)
        result = RunResult(model=label, trace=tracer.display, fdc=box.fdc_label)
        for text in turns:
            turn = await session.send(text)
            result.turns.append(turn)
            if on_turn is not None:
                on_turn(turn)
    result.summary = tracer.summary()
    return result
