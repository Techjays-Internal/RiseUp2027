"""VerdictIQ CLI: run, eval, generate, show-trace, raw-loop."""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Optional

import typer
from rich.console import Console
from rich.markup import escape
from rich.panel import Panel
from rich.table import Table

from .config import REPO_ROOT, RUNS_DIR, get_settings
from .llm import LLMUnavailable, make_llm
from .models import Verdict
from .trace import Tracer, load_trace, rich_printer, trace_table

if str(REPO_ROOT) not in sys.path:  # evals/ and data/ live at the repo root
    sys.path.insert(0, str(REPO_ROOT))



def _force_utf8_streams() -> None:
    """Windows consoles / redirected output default to cp1252, which cannot encode → ✓ ·.

    Reconfigure stdout/stderr to UTF-8 (replacing anything unencodable) before Rich creates its Console.
    """
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is None:
            continue
        try:
            reconfigure(encoding="utf-8", errors="replace")
        except (ValueError, OSError, TypeError):
            pass


_force_utf8_streams()

app = typer.Typer(add_completion=False, help="Extraction reads your documents. VerdictIQ decides if they're right.",
                  pretty_exceptions_enable=False)
console = Console()
LLM_MODES = ("subapi", "mock")
SUITES = ("golden", "qa", "all")

LLM_OPT = typer.Option(None, "--llm", help="subapi (default, real model via SubAPI) or mock (deterministic, offline)")
VERDICT_STYLE = {Verdict.PASS: "green", Verdict.PASS_EXPLAINED: "green", Verdict.MISMATCH: "red",
                 Verdict.NEEDS_REVIEW: "yellow", Verdict.CANNOT_CHECK: "yellow"}


def _die(message: str, code: int = 2) -> None:
    console.print(f"[bold red]{escape(message)}[/bold red]", highlight=False)
    raise typer.Exit(code)


def _available_packs() -> list[str]:
    from .rules.engine import PACKS_DIR
    if not PACKS_DIR.is_dir():
        return []
    return sorted(d.name for d in PACKS_DIR.iterdir() if d.is_dir() and (d / "rules.yaml").is_file())


def _check_pack(pack: str) -> None:
    packs = _available_packs()
    if pack not in packs:
        _die(f"Unknown pack '{pack}'. Available: {', '.join(packs) or '(none)'}")


def _check_llm_mode(mode: Optional[str]) -> None:
    effective = (mode or get_settings().llm_mode).lower()
    if effective not in LLM_MODES:
        source = "--llm" if mode else "VERDICTIQ_LLM"
        _die(f"Unknown {source} '{mode or effective}' (use subapi or mock)")


def _llm(mode: Optional[str]):
    _check_llm_mode(mode)
    settings = get_settings(mode)
    llm = make_llm(settings)
    if hasattr(llm, "ping"):
        llm.ping()
    return settings, llm


def _summarize_names(names: list[str], limit: int = 15) -> str:
    if not names:
        return "(none - run `verdictiq generate`)"
    shown = names[:limit]
    text = f"{shown[0]}..{shown[-1]}" if len(shown) > 3 else ", ".join(shown)
    return text + (f" (and {len(names) - limit} more)" if len(names) > limit else "")


def _case_dir(pack: str, case: str) -> Path:
    from .adapters.facts_json import CaseLoadError, list_cases
    try:
        known = list_cases(pack)
    except CaseLoadError as exc:
        _die(f"Cannot list cases: {exc}")
    for d in known:
        if d.name == case:
            return d
    for candidate in (Path(case), REPO_ROOT / case):
        if candidate.is_dir():
            return candidate
    _die(f"Case '{case}' not found for pack {pack}. Available: {_summarize_names([d.name for d in known])}"
         f" — or pass a folder path.")


def _fail_case_load(exc: Exception) -> None:
    lines = str(exc).splitlines() or [type(exc).__name__]
    msg = "\n".join(lines[:15]) + (f"\n... ({len(lines) - 15} more lines)" if len(lines) > 15 else "")
    console.print(f"[bold red]Cannot load case:[/bold red] {escape(msg)}", highlight=False)
    raise typer.Exit(4)


def _trace_display(path: Optional[Path]) -> str:
    """Repo-relative when inside the repo (runs/<file>; show-trace resolves it from any cwd), else absolute."""
    if not path:
        return "-"
    try:
        return path.resolve().relative_to(REPO_ROOT).as_posix()
    except ValueError:
        return str(path.resolve())


def _fail_unreachable(exc: LLMUnavailable) -> None:
    console.print(f"[bold red]{escape(str(exc))}[/bold red]")
    console.print("[dim]Tip: add --llm mock to run offline with the deterministic fake model.[/dim]")
    raise typer.Exit(3)


@app.command()
def run(pack: str = typer.Option("freight_ratecard", "--pack"), case: str = typer.Option(..., "--case"),
        llm: Optional[str] = LLM_OPT) -> None:
    """Check one case and stream the trace live, ending with the verdict panel."""
    from .graph import run_case
    from .models import Verdict
    from pydantic import ValidationError

    from .adapters.facts_json import CaseLoadError, load_case
    from .rules.engine import load_pack_by_id
    _check_pack(pack)
    _check_llm_mode(llm)
    case_dir = _case_dir(pack, case)
    try:
        load_case(case_dir)  # validate the case data up front: a clean message instead of a stack trace
    except (CaseLoadError, ValidationError) as exc:
        _fail_case_load(exc)
    try:
        settings, client = _llm(llm)
    except LLMUnavailable as exc:
        _fail_unreachable(exc)
    tracer = Tracer(on_event=rich_printer(console))
    console.rule(f"VerdictIQ · {case_dir.name} · pack {pack} · llm {client.name}" + (f" ({settings.model})" if client.name != "mock" else ""))
    try:
        state = run_case(case_dir, load_pack_by_id(pack), client, tracer)
    except LLMUnavailable as exc:
        _fail_unreachable(exc)
    except (CaseLoadError, ValidationError) as exc:
        _fail_case_load(exc)
    v: Verdict = state["verdict"]
    body = Table.grid(padding=(0, 2))
    body.add_row("[bold]Verdict[/bold]", f"[bold {VERDICT_STYLE[v]}]{v.value}[/bold {VERDICT_STYLE[v]}]")
    body.add_row("Failed rules", ", ".join(state.get("failed_rules", [])) or "none")
    if state.get("overcharge"):
        body.add_row("Overcharge", f"{state['overcharge']:.2f} {state['bundle'].invoice.currency}")
    ev = state.get("evidence", [])
    for e in ev[:8]:
        where = " · ".join(x for x in (e.doc_id, e.clause, f"line {e.line_id}" if e.line_id else None) if x)
        body.add_row("Evidence", f"[dim]{where}[/dim]  {e.text}")
    for r in [r for r in state.get("rule_results", []) if r.status == "fail"][:6]:
        body.add_row("Calculation", f"{r.rule_id}: {r.calculation}")
    for inv in state.get("investigations", []):
        body.add_row("Investigation", f"{inv.rule_id}/{inv.line_id} → {inv.resolution} "
                     f"({len(inv.steps)} steps: {', '.join(s.action for s in inv.steps)})")
    body.add_row("Explanation", f"{state.get('explanation', '')} [dim]({state.get('explanation_source')})[/dim]")
    body.add_row("Totals", f"{tracer.llm_calls} LLM calls · {tracer.tokens_in}+{tracer.tokens_out} tokens · "
                 f"{tracer.elapsed_ms:.0f} ms · est. ${tracer.cost_usd:.4f} (API-equivalent)")
    body.add_row("Trace", _trace_display(tracer.path))
    console.print(Panel(body, title=f"{case_dir.name} → {v.value}", border_style=VERDICT_STYLE[v]))


@app.command("eval")
def eval_cmd(pack: str = typer.Option("freight_ratecard", "--pack"), llm: Optional[str] = LLM_OPT,
             case: Optional[list[str]] = typer.Option(None, "--case", help="limit to these case ids"),
             suite: str = typer.Option("all", "--suite", help="golden, qa or all")) -> None:
    """Run all cases, compare with expected.json, print metrics and write evals/reports/."""
    from evals.run_evals import run_evals
    if suite not in SUITES:
        _die(f"Unknown --suite '{suite}' (use golden, qa or all)")
    _check_pack(pack)
    _check_llm_mode(llm)
    try:
        import inspect
        if "suite" in inspect.signature(run_evals).parameters:
            report = run_evals(pack, llm, cases=case, console=console, suite=suite)
        elif suite != "all":  # older run_evals without suites
            _die(f"--suite {suite} is not supported by this version of evals/run_evals.py")
        else:
            report = run_evals(pack, llm, cases=case, console=console)
    except LLMUnavailable as exc:
        _fail_unreachable(exc)
    except ValueError as exc:  # e.g. "no matching cases" for --case / --suite
        _die(f"Cannot run eval: {exc}")
    s = report["summary"]
    if not s.get("cases"):
        _die(f"No cases ran for pack {pack} (suite {suite}"
             + (f", --case {' '.join(case)}" if case else "") + "). Check the case ids or run `verdictiq generate`.")
    raise typer.Exit(0 if s["errors"] == 0 else 1)


@app.command()
def generate(pack: str = typer.Option("freight_ratecard", "--pack"), seed: int = typer.Option(42, "--seed")) -> None:
    """(Re)generate the synthetic cases with a fixed seed."""
    from data.generator import generate as gen
    _check_pack(pack)
    paths = gen(pack_id=pack, seed=seed)
    console.print(f"Generated {len(paths)} cases for {pack} (seed {seed}).")


@app.command("show-trace")
def show_trace(path: Path) -> None:
    """Pretty-print a trace JSONL file (path relative to cwd, the repo root, or runs/)."""
    from pydantic import ValidationError
    candidates = [path, REPO_ROOT / path, RUNS_DIR / path, RUNS_DIR / path.name]
    found = next((c for c in candidates if c.is_file()), None)
    if found is None:
        _die(f"Trace file not found: {path} (looked in the current folder, {REPO_ROOT} and {RUNS_DIR})")
    try:
        events = load_trace(found)
    except (ValidationError, ValueError, OSError) as exc:
        _die(f"Cannot read trace {found}: {str(exc).splitlines()[0][:200]}")
    console.print(trace_table(events))
    end = next((e for e in reversed(events) if e.kind == "run_end"), None)
    if end:
        console.print(f"Total: {end.meta.get('total_tokens', 0)} tokens · {end.latency_ms:.0f} ms · "
                      f"est. ${end.meta.get('total_cost_usd', 0):.4f} · verdict {end.name}")


@app.command("raw-loop")
def raw_loop(case: str = typer.Option(..., "--case"), pack: str = typer.Option("freight_ratecard", "--pack"),
             line: Optional[str] = typer.Option(None, "--line"), llm: Optional[str] = LLM_OPT) -> None:
    """Hand-written agent loop with no framework (for comparison)."""
    from pydantic import ValidationError

    from .adapters.facts_json import CaseLoadError
    from .raw_loop import run_raw_loop
    _check_pack(pack)
    _check_llm_mode(llm)
    case_dir = _case_dir(pack, case)
    try:
        _, client = _llm(llm)
        tracer = Tracer(run_id=None, on_event=rich_printer(console))
        out = run_raw_loop(case_dir, client, tracer, line)
    except LLMUnavailable as exc:
        _fail_unreachable(exc)
    except (CaseLoadError, ValidationError) as exc:
        _fail_case_load(exc)
    console.print(Panel(f"line {out['line_id']} → [bold]{out['verdict']}[/bold] after {out['steps']} tool calls · "
                        f"{tracer.tokens} tokens · {tracer.elapsed_ms:.0f} ms", title=f"raw loop · {case}"))


if __name__ == "__main__":
    app()
