"""The Step 2 loop rebuilt on Pydantic AI. A spike, not the agent.

    cd backend
    uv run python ../spikes/pydantic_ai/spike.py --case A1
    uv run python ../spikes/pydantic_ai/spike.py --case A1 --max-steps 1
    uv run python ../spikes/pydantic_ai/spike.py --case A1 --fake

Same mailbox, tools, prompt and settings as spikes/raw_loop, so the two
runs compare like for like. What the framework does here instead of
hand-written code: tool schemas and argument checks (from the function
signatures), the message history, the typed brief, retries, and limits.

Output modes (--output):
    split     Default. One agent gathers with tools and plain text. Then a
              second call, with no tools and a JSON schema, writes the
              typed brief. The only mode that worked on this model.
    tool      One agent. The brief is a tool call. Kept to show the failure.
    native    One agent. JSON schema on every call. Kept to show the failure.
    prompted  One agent. The schema is described in the prompt. Not run.

Never put spikes/ itself on sys.path: this folder is named pydantic_ai and
would shadow the library.
"""

import argparse
import asyncio
import json
import pathlib
import sys
import time
from typing import Annotated, Any

import dotenv
import httpx
import pydantic
import pydantic_ai
from pydantic_ai import capabilities
from pydantic_ai import exceptions
from pydantic_ai import messages as pai_messages
from pydantic_ai import tools as pai_tools
from pydantic_ai.models import ollama as ollama_models
from pydantic_ai.models import test as test_models
from pydantic_ai.providers import ollama as ollama_providers

RAW_LOOP = pathlib.Path(__file__).resolve().parents[1] / "raw_loop"
sys.path.insert(0, str(RAW_LOOP))
import mail_tools  # noqa: E402
import run as raw_loop  # noqa: E402

MAX_STEPS = 8
MAX_OUTPUT_TOKENS = 800
RUN_TIMEOUT_SECONDS = 120.0
# Requests past max steps that a retry may still use before a hard stop.
RETRY_HEADROOM = 2

# For the one-agent modes: the raw loop's rules, minus its text layout.
SYSTEM_TYPED = raw_loop.SYSTEM.split("When done")[0] + (
    "When done, give the brief: the situation in one or two sentences, one "
    "evidence item per message (its id, the fact and why it matters), and "
    "the gaps (what is needed but was not found). Use an empty list when "
    "there is no evidence or no gap."
)
WRITE_NOW = (
    "Now give that brief as data. Cite only message ids that a tool returned."
)

# Three ways to treat thinking. "unified" is the framework's own switch.
THINKING: dict[str, dict[str, Any]] = {
    "unified": {"thinking": False},
    "openai": {"openai_reasoning_effort": "none"},
    "on": {},
}


class EvidenceItem(pydantic.BaseModel):
    """One fact from earlier mail."""

    message_id: str = pydantic.Field(
        pattern=r"^m-[0-9a-f]{10}$",
        description="The id of the message, exactly as a tool returned it.",
    )
    fact: str = pydantic.Field(description="The fact, and why it matters.")


class Brief(pydantic.BaseModel):
    """The evidence brief a run hands back."""

    situation: str = pydantic.Field(description="One or two sentences.")
    evidence: list[EvidenceItem]
    gaps: list[str] = pydantic.Field(
        description="What is needed but was not found. Empty if nothing."
    )


class State:
    """What the spike counts while the run goes on."""

    def __init__(self) -> None:
        """Starts every count at zero."""
        self.model_calls = 0
        self.tool_calls = 0
        self.bad_calls = 0
        self.forced = False


def model_settings(arguments: argparse.Namespace) -> Any:
    """The same settings as the raw loop, plus the thinking switch."""
    return {
        "temperature": 0,
        "seed": 0,
        "max_tokens": MAX_OUTPUT_TOKENS,
        **THINKING[arguments.thinking],
    }


def cited_ids_check(mailbox: mail_tools.Mailbox, trigger: str) -> Any:
    """An output check: a brief may only cite ids a tool handed over."""

    def cited_ids_were_returned(brief: Brief) -> Brief:
        unseen = [
            item.message_id
            for item in brief.evidence
            if item.message_id not in mailbox.returned
            and item.message_id != trigger
        ]
        if unseen:
            # The framework sends this text back and asks again.
            raise pydantic_ai.ModelRetry(
                f"No tool returned these ids: {', '.join(unseen)}. "
                "Cite only ids from tool results."
            )
        return brief

    return cited_ids_were_returned


def build_agent(
    model: Any,
    mailbox: mail_tools.Mailbox,
    trigger: str,
    state: State,
    arguments: argparse.Namespace,
) -> pydantic_ai.Agent[None, Any]:
    """Builds the gathering agent: two tools, checked arguments."""

    def traced(name: str, shown: str, started: float, result: Any) -> None:
        content = json.dumps(result, ensure_ascii=False)
        state.tool_calls += 1
        print(
            f"        tool   {time.perf_counter() - started:6.2f}s  "
            f"{name}({shown})  ->  {mail_tools.count_items(result)} items, "
            f"{len(content)} chars"
        )

    def search_mail(
        query: Annotated[str, pydantic.Field(min_length=1)],
        limit: Annotated[int, pydantic.Field(ge=1, le=8)] = 5,
    ) -> dict[str, Any]:
        """Keyword search over the mailbox owner's earlier mail.

        Returns the best matches: id, thread_id, date, sender, subject and
        a short snippet.

        Args:
            query: Keywords, such as names, companies, contract numbers or
                amounts.
            limit: How many results, 1 to 8.
        """
        started = time.perf_counter()
        result = mailbox.search_mail(query, limit)
        traced("search_mail", f"{query!r}, {limit}", started, result)
        return result

    def get_thread(thread_id: str) -> dict[str, Any]:
        """Read the messages of one thread, oldest first.

        Args:
            thread_id: A thread_id that search_mail returned. Looks like
                t-815342f855.
        """
        started = time.perf_counter()
        result = mailbox.get_thread(thread_id)
        if "error" in result:
            # The framework hands this text back to the model.
            raise pydantic_ai.ModelRetry(f"{result['error']}. {result['hint']}")
        traced("get_thread", repr(thread_id), started, result)
        return result

    async def hide_tools_on_last_step(
        ctx: pydantic_ai.RunContext[None],
        tool_defs: list[pai_tools.ToolDefinition],
    ) -> list[pai_tools.ToolDefinition]:
        """One-agent modes: on the last step, offer no mail tools."""
        if ctx.run_step >= arguments.max_steps:
            state.forced = True
            return []
        return tool_defs

    outputs: dict[str, Any] = {
        "split": str,
        "tool": Brief,
        "native": pydantic_ai.NativeOutput(Brief),
        "prompted": pydantic_ai.PromptedOutput(Brief),
    }
    split = arguments.output == "split"
    agent: pydantic_ai.Agent[None, Any] = pydantic_ai.Agent(
        model,
        output_type=outputs[arguments.output],
        # Split mode keeps the raw loop's prompt word for word.
        system_prompt=raw_loop.SYSTEM if split else SYSTEM_TYPED,
        tools=[search_mail, get_thread],
        model_settings=model_settings(arguments),
        retries=2,
        capabilities=(
            []
            if split
            else [capabilities.PrepareTools(hide_tools_on_last_step)]
        ),
    )
    if not split:
        agent.output_validator(cited_ids_check(mailbox, trigger))
    return agent


def build_writer(
    model: Any,
    mailbox: mail_tools.Mailbox,
    trigger: str,
    arguments: argparse.Namespace,
) -> pydantic_ai.Agent[None, Brief]:
    """Builds the brief writer: no tools, output held to the schema."""
    writer: pydantic_ai.Agent[None, Brief] = pydantic_ai.Agent(
        model,
        output_type=pydantic_ai.NativeOutput(Brief),
        model_settings=model_settings(arguments),
        retries=2,
    )
    writer.output_validator(cited_ids_check(mailbox, trigger))
    return writer


def _shape(part: Any) -> str:
    """One part of a message, as kind, tool name and size."""
    kind = getattr(part, "part_kind", type(part).__name__)
    name = getattr(part, "tool_name", "") or ""
    body = getattr(part, "args", None)
    if body is None:
        body = getattr(part, "content", "")
    text = body if isinstance(body, str) else json.dumps(body, default=str)
    return f"{kind}:{name}({len(text)} chars: {text[:110]!r})"


def _usage(holder: Any) -> Any:
    """The usage of a run, whether the library exposes it as a method."""
    usage = holder.usage
    return usage() if callable(usage) else usage


def as_text(brief: Brief) -> str:
    """The typed brief in the raw loop's layout, for the shared report."""
    lines = [f"SITUATION: {brief.situation}", "EVIDENCE:"]
    lines += [f"- {e.message_id}: {e.fact}" for e in brief.evidence] or ["none"]
    lines.append(f"GAPS: {'; '.join(brief.gaps) or 'none'}")
    return "\n".join(lines)


async def run(arguments: argparse.Namespace) -> int:
    """Runs one trigger and prints the brief and the trace."""
    env = dotenv.dotenv_values(mail_tools.ROOT / ".env")
    base_url = (
        env.get("OLLAMA_BASE_URL") or "http://localhost:11434/v1"
    ).rstrip("/")
    model_name = arguments.model or (env.get("LLM_MODEL") or "").removeprefix(
        "ollama:"
    )
    split = arguments.output == "split"

    trigger: str = arguments.trigger or ""
    goal: str | None = arguments.goal
    as_of: str | None = arguments.as_of
    case: dict[str, Any] | None = None
    if arguments.case:
        key = json.loads(
            (mail_tools.MAILBOX / "answer_key.json").read_text("utf-8")
        )
        case = next(c for c in key["cases"] if c["case_id"] == arguments.case)
        trigger, as_of = case["trigger_id"], case["as_of"]
        goal = goal or case["goal"]
    if not trigger:
        print("Give a trigger (free text or a message id) or --case.")
        return 2

    mailbox = mail_tools.Mailbox(as_of=None)
    if trigger in mailbox.by_id and not as_of:
        as_of = mailbox.by_id[trigger]["sent_at"]
    mailbox.as_of = as_of or "9999"

    context = 0
    fake_brief = {
        "situation": "From the fake model.",
        "evidence": [],
        "gaps": ["The fake model reads nothing."],
    }
    if arguments.fake:
        # No network. The gatherer calls search_mail once, then stops.
        model: Any = test_models.TestModel(
            call_tools=["search_mail"],
            custom_output_text="Gathering done." if split else None,
            custom_output_args=None if split else fake_brief,
        )
        # The fake only accepts a JSON schema if its profile says so.
        write_model: Any = test_models.TestModel(
            custom_output_text=json.dumps(fake_brief),
            profile=pydantic_ai.ModelProfile(supports_json_schema_output=True),
        )
        model_name = "test (FAKE MODEL, no network)"
    else:
        model = write_model = ollama_models.OllamaModel(
            model_name,
            provider=ollama_providers.OllamaProvider(base_url=base_url),
        )
        context = raw_loop.context_length(
            httpx.Client(timeout=30.0), base_url.removesuffix("/v1"), model_name
        )

    print(f"framework  pydantic-ai {pydantic_ai.__version__}")
    print(f"model      {model_name}  (context {context}, {base_url})")
    print(f"thinking   {arguments.thinking}  output mode {arguments.output}")
    print(f"trigger    {trigger[:70]}")
    print(f"as_of      {as_of or 'none (whole mailbox)'}")
    print(f"goal       {goal or 'none'}")
    print(f"max steps  {arguments.max_steps}")
    print()

    state = State()
    agent = build_agent(model, mailbox, trigger, state, arguments)
    prompt = raw_loop.trigger_text(mailbox, trigger, goal)
    steps: list[dict[str, Any]] = []
    thinking_parts = 0
    brief: Brief | None = None
    history: list[Any] | None = None
    stop = "error"
    started = time.perf_counter()

    def step_line(record: dict[str, Any], finish: Any, note: str) -> None:
        steps.append(record)
        print(
            f"step {len(steps)}  model  {record['latency']:6.1f}s  "
            f"in {record['prompt_tokens']:>5}  "
            f"out {record['completion_tokens']:>4}  finish={finish}  {note}"
        )

    try:
        async with agent.iter(
            prompt,
            usage_limits=pydantic_ai.UsageLimits(
                request_limit=arguments.max_steps + RETRY_HEADROOM
            ),
            timeout=RUN_TIMEOUT_SECONDS,
        ) as agent_run:
            mark = time.perf_counter()
            # Each node arrives before it runs. Our code runs in between.
            async for node in agent_run:
                now = time.perf_counter()
                if pydantic_ai.Agent.is_model_request_node(node):
                    for part in node.request.parts:
                        if isinstance(part, pai_messages.RetryPromptPart):
                            state.bad_calls += 1
                            print(
                                f"        retry  sent back to the model "
                                f"({part.tool_name or 'output'}): "
                                f"{part.model_response()[:300]!r}"
                            )
                        elif arguments.verbose:
                            print(f"        sent   {_shape(part)}")
                    if split and state.model_calls >= arguments.max_steps - 1:
                        # Our own stopping rule: keep the last call for
                        # the brief, and leave the loop here.
                        state.forced = True
                        history = list(agent_run.all_messages())
                        if not any(m is node.request for m in history):
                            history.append(node.request)
                        break
                    state.model_calls += 1
                elif pydantic_ai.Agent.is_call_tools_node(node):
                    response = node.model_response
                    thinking_parts += sum(
                        isinstance(p, pai_messages.ThinkingPart)
                        for p in response.parts
                    )
                    note = "forced final (max_steps)" if state.forced else ""
                    if arguments.verbose:
                        shapes = ", ".join(_shape(p) for p in response.parts)
                        note += f"  parts=[{shapes}]"
                    step_line(
                        {
                            "latency": now - mark,
                            "prompt_tokens": response.usage.input_tokens,
                            "completion_tokens": response.usage.output_tokens,
                        },
                        getattr(response, "finish_reason", "?"),
                        note,
                    )
                mark = now
            if agent_run.result is not None:
                if split:
                    history = list(agent_run.all_messages())
                else:
                    brief = agent_run.result.output
                    stop = "max_steps" if state.forced else "finished"

        if split and history is not None:
            writer = build_writer(write_model, mailbox, trigger, arguments)
            sent = time.perf_counter()
            written = await writer.run(
                raw_loop.OUT_OF_STEPS if state.forced else WRITE_NOW,
                message_history=history,
                usage_limits=pydantic_ai.UsageLimits(
                    request_limit=1 + RETRY_HEADROOM
                ),
                timeout=RUN_TIMEOUT_SECONDS,
            )
            usage = _usage(written)
            note = "typed brief, no tools"
            if state.forced:
                note += ", forced (max_steps)"
            if usage.requests > 1:
                note += f", {usage.requests} requests (output was sent back)"
            step_line(
                {
                    "latency": time.perf_counter() - sent,
                    "prompt_tokens": usage.input_tokens,
                    "completion_tokens": usage.output_tokens,
                },
                "stop",
                note,
            )
            brief = written.output
            stop = "max_steps" if state.forced else "finished"
    except exceptions.UsageLimitExceeded as problem:
        stop = "usage_limit"
        print(f"\nRUN STOPPED: {problem}")
    except TimeoutError as problem:
        stop = "timeout"
        print(f"\nRUN STOPPED: {type(problem).__name__}: {problem}")
    except exceptions.AgentRunError as problem:
        print(f"\nRUN FAILED: {type(problem).__name__}: {problem}")

    total = time.perf_counter() - started
    print()
    print("=== trace summary ===")
    print(f"model         {model_name}")
    print(f"stop reason   {stop}")
    print(f"model calls   {len(steps)}")
    print(f"tool calls    {state.tool_calls}  (sent back: {state.bad_calls})")
    print(f"tokens in     {sum(s['prompt_tokens'] for s in steps)}")
    print(f"tokens out    {sum(s['completion_tokens'] for s in steps)}")
    print(
        f"peak prompt   "
        f"{max((s['prompt_tokens'] for s in steps), default=0)} of {context}"
    )
    print(f"thinking parts in replies   {thinking_parts}")
    print(f"wall time     {total:.1f}s")

    print()
    print("=== brief (typed, shown as text) ===")
    text = as_text(brief) if brief else ""
    print(text or "(none)")
    print()
    raw_loop.report(mailbox, text, trigger, case, state.tool_calls)
    return 0 if brief else 1


def main() -> None:
    """Parses the command line and runs one trigger."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    parser.add_argument("trigger", nargs="?", help="Free text or message id.")
    parser.add_argument("--case", help="A case_id from the answer key.")
    parser.add_argument("--as-of", help="Tools see only mail before this.")
    parser.add_argument("--goal", help="What the brief is for.")
    parser.add_argument("--model", help="Ollama model. Default: from .env.")
    parser.add_argument("--max-steps", type=int, default=MAX_STEPS)
    parser.add_argument("--thinking", choices=list(THINKING), default="unified")
    parser.add_argument(
        "--output",
        choices=["split", "tool", "native", "prompted"],
        default="split",
    )
    parser.add_argument("--fake", action="store_true", help="No network.")
    parser.add_argument(
        "--verbose", action="store_true", help="Show message parts."
    )
    arguments = parser.parse_args()
    if arguments.max_steps < 1:
        parser.error("--max-steps must be at least 1")
    sys.exit(asyncio.run(run(arguments)))


if __name__ == "__main__":
    main()
