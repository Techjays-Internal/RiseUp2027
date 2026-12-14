"""VerdictIQ CLI: run, eval, generate, show-trace, raw-loop, pending, approve, reject, holds."""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Optional

import typer
from rich.console import Console
from rich.markup import escape
from rich.panel import Panel
from rich.table import Table

from .config import REPO_ROOT, get_settings, holds_dir, runs_dir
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
SUITES = ("golden", "qa", "harness", "dev", "heldout", "all")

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
        return path.resolve().as_posix()


def _register():
    from .actions.hold import Register
    return Register(holds_dir() / "register.jsonl")


def _proposal_panel(p) -> Panel:
    body = Table.grid(padding=(0, 2))
    body.add_row("Invoice", escape(p.invoice_number))
    body.add_row("Vendor", escape(p.vendor))
    body.add_row("Disputed amount", f"[bold red]{p.disputed_amount:.2f} {escape(p.currency)}[/bold red] "
                 f"of {p.invoice_total:.2f}")
    lines = Table("line", "billed", "allowed", "qty", "difference", "source")
    for ln in p.lines:
        lines.add_row(escape(ln.line_id), f"{ln.billed_rate:.2f}", f"{ln.allowed_rate:.2f}", f"{ln.quantity:g}",
                      f"{ln.difference:.2f}", escape(" · ".join(x for x in (ln.doc_id, ln.clause) if x)))
    body.add_row("Lines", lines)
    body.add_row("Next step", escape(p.next_step))
    return Panel(body, title="Payment hold proposal", border_style="red")


def _fail_unreachable(exc: LLMUnavailable) -> None:
    console.print(f"[bold red]{escape(str(exc))}[/bold red]")
    console.print("[dim]Tip: add --llm mock to run offline with the deterministic fake model.[/dim]")
    raise typer.Exit(3)


@app.command()
def run(pack: str = typer.Option("freight_ratecard", "--pack"), case: str = typer.Option(..., "--case"),
        llm: Optional[str] = LLM_OPT,
        fault: Optional[str] = typer.Option(None, "--fault", help="inject faults for failure tests, e.g. "
                                            "find_amendment=raise;llm=timeout:1 (overrides VERDICTIQ_FAULTS)"),
        no_action: bool = typer.Option(False, "--no-action", help="do not propose a payment hold")) -> None:
    """Check one case and stream the trace live, ending with the verdict panel."""
    from .graph import open_checkpointer, run_case
    from .harness.faults import parse_faults
    from .models import Verdict
    from pydantic import ValidationError

    from .adapters.facts_json import CaseLoadError, load_case
    from .rules.engine import load_pack_by_id
    _check_pack(pack)
    _check_llm_mode(llm)
    case_dir = _case_dir(pack, case)
    try:
        faults = parse_faults(fault if fault is not None else get_settings().faults)
    except ValueError as exc:
        _die(f"Invalid --fault / VERDICTIQ_FAULTS: {exc}")
    try:
        load_case(case_dir)  # validate the case data up front: a clean message instead of a stack trace
    except (CaseLoadError, ValidationError) as exc:
        _fail_case_load(exc)
    try:
        settings, client = _llm(llm)
    except LLMUnavailable as exc:
        _fail_unreachable(exc)
    actions = not no_action
    tracer = Tracer(runs_dir=runs_dir(), on_event=rich_printer(console))
    console.rule(f"VerdictIQ · {case_dir.name} · pack {pack} · llm {client.name}" + (f" ({settings.model})" if client.name != "mock" else ""))
    checkpointer = open_checkpointer(runs_dir() / "checkpoints.sqlite") if actions else None
    try:
        state = run_case(case_dir, load_pack_by_id(pack), client, tracer, faults=faults, actions=actions,
                         checkpointer=checkpointer, register=_register())
    except LLMUnavailable as exc:
        _fail_unreachable(exc)
    except (CaseLoadError, ValidationError) as exc:
        _fail_case_load(exc)
    finally:
        if checkpointer is not None:
            checkpointer.conn.close()
    v: Verdict = state["verdict"]
    body = Table.grid(padding=(0, 2))
    body.add_row("[bold]Verdict[/bold]", f"[bold {VERDICT_STYLE[v]}]{v.value}[/bold {VERDICT_STYLE[v]}]")
    body.add_row("Failed rules", ", ".join(state.get("failed_rules", [])) or "none")
    if state.get("recommendation"):
        body.add_row("Recommendation", escape(state["recommendation"].text))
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
    for w in state.get("warnings", []):
        body.add_row("[yellow]Warnings[/yellow]", escape(w))
    body.add_row("Explanation", f"{state.get('explanation', '')} [dim]({state.get('explanation_source')})[/dim]")
    body.add_row("Totals", f"{tracer.llm_calls} LLM calls · {tracer.tokens_in}+{tracer.tokens_out} tokens · "
                 f"{tracer.elapsed_ms:.0f} ms · est. ${tracer.cost_usd:.4f} (API-equivalent)")
    body.add_row("Trace", _trace_display(tracer.path))
    console.print(Panel(body, title=f"{case_dir.name} → {v.value}", border_style=VERDICT_STYLE[v]))
    console.print(f"Trace file: {_trace_display(tracer.path)}", soft_wrap=True, highlight=False)
    if state.get("action_status") == "awaiting_approval" and state.get("hold_proposal"):
        console.print(_proposal_panel(state["hold_proposal"]))
        rid = tracer.run_id
        console.print(f"[bold yellow]AWAITING_APPROVAL · run {rid}[/bold yellow]", soft_wrap=True, highlight=False)
        console.print(f'approve: verdictiq approve {rid}   reject: verdictiq reject {rid} --reason "..."',
                      soft_wrap=True, highlight=False, markup=False)


@app.command("eval")
def eval_cmd(pack: str = typer.Option("freight_ratecard", "--pack"), llm: Optional[str] = LLM_OPT,
             case: Optional[list[str]] = typer.Option(None, "--case", help="limit to these case ids"),
             suite: str = typer.Option("all", "--suite", help="golden, qa, harness, dev (= all: the tuning set) or heldout (run once, at the end)"),
             with_actions: bool = typer.Option(False, "--with-actions",
                                               help="also score payment-hold proposals (never approves)"),
             weaken: Optional[str] = typer.Option(None, "--weaken",
                                                  help="eval-only weakened agent to check the evals can fail: "
                                                       "no_investigate, no_amendment_tool or small_model"),
             repeat: int = typer.Option(1, "--repeat", min=1, max=10,
                                        help="run the whole suite N times and report the spread between runs")) -> None:
    """Run all cases, compare with expected.json, print metrics and write evals/reports/."""
    from evals.run_evals import run_evals
    if suite not in SUITES:
        _die(f"Unknown --suite '{suite}' (use golden, qa, harness, dev, heldout or all)")
    _check_pack(pack)
    _check_llm_mode(llm)
    from .harness.weaken import WEAKEN_MODES
    if weaken is not None and weaken not in WEAKEN_MODES:
        _die(f"Unknown --weaken '{weaken}' (use {', '.join(WEAKEN_MODES)})")
    if repeat > 1:
        from evals.run_evals import run_repeated
        try:
            reports, path = run_repeated(repeat, pack, llm, cases=case, console=console, suite=suite,
                                         with_actions=with_actions, weaken=weaken)
        except LLMUnavailable as exc:
            _fail_unreachable(exc)
        except ValueError as exc:
            _die(f"Cannot run eval: {exc}")
        console.print(f"Variance report: {path}")
        raise typer.Exit(0 if all(r["summary"]["errors"] == 0 for r in reports) else 1)
    try:
        import inspect
        if weaken:
            report = run_evals(pack, llm, cases=case, console=console, suite=suite, with_actions=with_actions,
                               weaken=weaken)
        elif with_actions:
            report = run_evals(pack, llm, cases=case, console=console, suite=suite, with_actions=True)
        elif "suite" in inspect.signature(run_evals).parameters:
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
    rdir = runs_dir()
    candidates = [path, REPO_ROOT / path, rdir / path, rdir / path.name]
    found = next((c for c in candidates if c.is_file()), None)
    if found is None:
        _die(f"Trace file not found: {path} (looked in the current folder, {REPO_ROOT} and {rdir})")
    try:
        events = load_trace(found)
    except (ValidationError, ValueError, OSError) as exc:
        _die(f"Cannot read trace {found}: {str(exc).splitlines()[0][:200]}")
    console.print(trace_table(events))
    end = next((e for e in reversed(events) if e.kind in ("run_end", "run_paused")), None)
    if end:
        ms = end.latency_ms or end.meta.get("active_ms", 0) or 0
        console.print(f"Total: {end.meta.get('total_tokens', 0)} tokens · {ms:.0f} ms · "
                      f"est. ${end.meta.get('total_cost_usd', 0):.4f} · verdict {end.name}"
                      + (f" · action {end.meta['action_status']}" if end.meta.get("action_status") else "")
                      + (" · AWAITING_APPROVAL" if end.kind == "run_paused" else ""))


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


# --- payment-hold approval ------------------------------------------------------------
@app.command()
def pending() -> None:
    """List runs paused on a payment-hold proposal."""
    from .graph import list_pending, open_checkpointer
    cp = open_checkpointer(runs_dir() / "checkpoints.sqlite")
    try:
        rows = list_pending(cp)
    finally:
        cp.conn.close()
    if not rows:
        console.print("No runs awaiting approval.")
        return
    t = Table(title="Awaiting approval")
    t.add_column("run id", no_wrap=True, min_width=max(len(r["run_id"]) for r in rows))  # copy-pasteable, never cut
    for col in ("case", "invoice", "disputed amount", "proposed at"):
        t.add_column(col, overflow="fold")
    for r in rows:
        t.add_row(r["run_id"], escape(r["case_id"]), escape(r["invoice_number"]),
                  f"{r['disputed_amount']:.2f} {escape(r['currency'])}", r["proposed_at"])
    console.print(t)


def _decide(run_id: str, decision: str, by: str, reason: str, llm: Optional[str]) -> None:
    from .actions.hold import ActionRefused, RegisterCorrupt
    from .graph import open_checkpointer, resume_case
    _check_llm_mode(llm)
    client = make_llm(get_settings(llm))  # resuming runs no model call, so no ping
    register = _register()
    cp = open_checkpointer(runs_dir() / "checkpoints.sqlite")
    try:
        tracer = Tracer(run_id=run_id, runs_dir=runs_dir(), append=True, write=(runs_dir() / f"{run_id}.jsonl").is_file())
        state = resume_case(run_id, decision, by=by, reason=reason, llm=client, tracer=tracer, checkpointer=cp,
                            register=register)
    except (ActionRefused, RegisterCorrupt) as exc:
        _die(str(exc))
    except OSError as exc:
        _die(f"could not write the register: {exc}. The run is still awaiting a decision; retry {decision}.")
    finally:
        cp.conn.close()
    p = state["hold_proposal"]
    word = "HELD" if state["action_status"] == "held" else "REJECTED"
    style = "bold red" if word == "HELD" else "bold yellow"
    console.print(f"[{style}]{word}[/{style}] · {escape(p.invoice_number)} · {p.disputed_amount:.2f} "
                  f"{escape(p.currency)} · register {_trace_display(register.path)}", soft_wrap=True, highlight=False)


BY_OPT = typer.Option("local-user", "--by", help="who decided (recorded in the register)")


@app.command()
def approve(run_id: str, by: str = BY_OPT, llm: Optional[str] = LLM_OPT) -> None:
    """Approve the payment hold of a paused run: writes a held record to the register."""
    _decide(run_id, "approve", by, "", llm)


@app.command()
def reject(run_id: str, reason: str = typer.Option(..., "--reason", help="why the hold is rejected"),
           by: str = BY_OPT, llm: Optional[str] = LLM_OPT) -> None:
    """Reject the payment hold of a paused run: writes a rejected record to the register."""
    _decide(run_id, "reject", by, reason, llm)


@app.command()
def holds() -> None:
    """Show the hold register."""
    from .actions.hold import RegisterCorrupt
    try:
        records = _register().records()
    except RegisterCorrupt as exc:
        _die(str(exc))
    if not records:
        console.print("The hold register is empty.")
        return
    t = Table(title="Hold register")
    for col in ("decided at", "decision", "invoice", "vendor", "amount", "by", "reason"):
        if col in ("decision", "amount", "by"):
            t.add_column(col, no_wrap=True)
        else:
            t.add_column(col, overflow="fold")
    for r in records:
        p = r.proposal
        t.add_row(r.decided_at, r.decision, escape(p.invoice_number), escape(p.vendor),
                  f"{p.disputed_amount:.2f} {escape(p.currency)}", escape(r.by), escape(r.reason))
    console.print(t)


if __name__ == "__main__":
    app()
