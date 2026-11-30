"""Command-line entry points: chat, persona, check, list."""

import json
import sys
import time
from typing import Callable, TypeVar

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import HumanMessage
from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from .data import load_schemes
from .graph import AgentState, _missing_fields, build_graph, initial_state, make_llm
from .personas import Persona, get_persona, load_personas
from .state import Scheme
from .trace import Tracer

console = Console()
MAX_PERSONA_TURNS = 6
PAUSE_BETWEEN_PERSONAS_S = 4  # free-tier providers cap requests per minute

T = TypeVar("T")


def _is_rate_limit(exc: BaseException) -> bool:
    text = f"{type(exc).__name__} {exc}"
    return "429" in text or "RESOURCE_EXHAUSTED" in text or "RateLimit" in text


def _with_backoff(fn: Callable[[], T], *, is_rate_limit: Callable[[BaseException], bool] = _is_rate_limit,
                  retries: int = 3, base_delay: float = 20) -> T:
    """Call fn; on a rate-limit error wait base_delay, 2x, 4x... and retry. Other errors propagate."""
    attempt = 0
    while True:
        try:
            return fn()
        except Exception as exc:
            attempt += 1
            if not is_rate_limit(exc) or attempt > retries:
                raise
            delay = base_delay * (2 ** (attempt - 1))
            console.print(f"[yellow]rate limited; waiting {delay:.0f}s before retry {attempt}/{retries}[/]")
            time.sleep(delay)


def _turn(graph, state: AgentState, text: str, tracer: Tracer | None = None) -> AgentState:
    """One user turn. Keeps the full conversation so short replies map to the last question.

    With a tracer, every model call and rule-engine call of the turn is recorded.
    """
    config = {"callbacks": [tracer]} if tracer is not None else None
    new = graph.invoke(
        {**state, "tracer": tracer, "messages": state["messages"] + [HumanMessage(content=text)]}, config=config
    )
    new["tracer"] = None
    return new


def _finish_trace(tracer: Tracer) -> None:
    """Print the step summary and append the run to traces/."""
    path = tracer.write()
    console.print(Panel(Text(tracer.summary()), title=f"trace (saved to {path})", style="dim"))


def _show(title: str, text: str, style: str, markdown: bool = True) -> None:
    body = Markdown(text) if markdown else Text(text)
    console.print(Panel(body, title=title, style=style))


def run_persona(llm: BaseChatModel, schemes: list[Scheme], persona: Persona, quiet: bool = False,
                tracer: Tracer | None = None) -> AgentState:
    """Send the persona's story, then answer each follow-up with only the fields that were asked."""
    graph = build_graph(llm, schemes)
    state = _turn(graph, initial_state(), persona.story, tracer)
    if not quiet:
        _show(f"{persona.name} says", persona.story, "cyan", markdown=False)
        _show("agent", state["messages"][-1].content, "green")
    turns = 0
    while not state["done"] and turns < MAX_PERSONA_TURNS:
        turns += 1
        asked = _missing_fields(state["results"])
        values = persona.profile.model_dump()
        answers = {k: values[k] for k in asked}
        reply = "Here are the details you asked for: " + json.dumps(answers)
        state = _turn(graph, state, reply, tracer)
        if not quiet:
            _show(f"{persona.name} says", reply, "cyan", markdown=False)
            _show("agent", state["messages"][-1].content, "green")
    return state


def chat() -> None:
    schemes = load_schemes()
    graph = build_graph(make_llm(), schemes)
    state = initial_state()
    tracer = Tracer()
    console.print(Panel(
        "Tell me about yourself: age, where you live, what you do, income, and anything else. Type 'exit' to quit.",
        title="Scheme helper", style="bold green",
    ))
    while True:
        try:
            text = console.input("[bold cyan]you>[/] ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if not text:
            continue
        if text.lower() in {"exit", "quit"}:
            break
        state = _turn(graph, state, text, tracer)
        _show("agent", state["messages"][-1].content, "green")
        if state["done"]:
            console.print("[dim]You can add or correct details to check again.[/]")
    if tracer.steps:
        _finish_trace(tracer)


def persona(name: str) -> None:
    tracer = Tracer()
    run_persona(make_llm(), load_schemes(), get_persona(name), tracer=tracer)
    _finish_trace(tracer)


def check() -> int:
    schemes = load_schemes()
    llm = make_llm()
    personas = load_personas()
    table = Table(title="Persona check (live model)")
    for col in ("persona", "expected", "got", "missing", "unexpected", "result"):
        table.add_column(col)
    failures = 0
    tracer = Tracer()
    for i, p in enumerate(personas):
        if i:
            time.sleep(PAUSE_BETWEEN_PERSONAS_S)
        try:
            state = _with_backoff(lambda: run_persona(llm, schemes, p, quiet=True, tracer=tracer))
        except Exception as exc:  # one bad call must not stop the run
            failures += 1
            table.add_row(p.name, str(len(p.expected_eligible)), "-", "-", "-", f"[red]ERROR[/] {type(exc).__name__}: {exc}"[:120])
            continue
        got = {r.scheme_id for r in state["results"] if r.status == "eligible"}
        want = set(p.expected_eligible)
        missing, unexpected = want - got, got - want
        ok = not missing and not unexpected
        failures += 0 if ok else 1
        table.add_row(
            p.name, str(len(want)), str(len(got)),
            ", ".join(sorted(missing)) or "-", ", ".join(sorted(unexpected)) or "-",
            "[green]PASS[/]" if ok else "[red]FAIL[/]",
        )
    console.print(table)
    console.print(f"{len(personas) - failures}/{len(personas)} personas passed")
    if tracer.steps:
        _finish_trace(tracer)
    return 1 if failures else 0


def main(argv: list[str] | None = None) -> int:
    args = argv if argv is not None else sys.argv[1:]
    if not args or args[0] == "chat":
        chat()
        return 0
    if args[0] == "persona" and len(args) == 2:
        persona(args[1])
        return 0
    if args[0] == "check":
        return check()
    if args[0] == "list":
        for p in load_personas():
            console.print(Text(f"{p.name}: {p.story[:80]}..."))
        return 0
    print("usage: python -m scheme_agent [chat | persona <name> | check | list]")
    return 2
