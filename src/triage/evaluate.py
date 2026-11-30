"""Run the agent over a gold set, score every field, and keep the evidence on disk."""

import json
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from statistics import mean

import anthropic

from triage.agent import TriageRun
from triage.schema import GoldCase
from triage.scoring import FIELDS, aggregate, score_case

# Worth recording and moving on from; anything else (bad key, bad request) stops the run.
TRANSIENT = (anthropic.RateLimitError, anthropic.InternalServerError, anthropic.APIConnectionError)


@dataclass
class CaseResult:
    case: GoldCase
    run: TriageRun | None
    scores: dict[str, float]
    error: str | None


@dataclass
class EvalReport:
    model: str
    effort: str
    prompt_version: str
    rows: list[CaseResult]
    backend: str = "api"

    @property
    def caveat(self) -> str:
        if self.backend != "subapi":
            return ""
        return ("via SubAPI (Claude Code CLI on a subscription): scores are real; cost is an "
                "API-price estimate from tokens that include CLI overhead, and latency includes "
                "CLI start-up")

    @property
    def summary(self) -> dict[str, float]:
        return aggregate([r.scores for r in self.rows])

    @property
    def cost_usd(self) -> float | None:
        costs = [r.run.cost_usd for r in self.rows if r.run]
        return None if any(c is None for c in costs) else sum(costs)

    @property
    def latencies(self) -> list[float]:
        return [r.run.latency_s for r in self.rows if r.run]


def load_gold(path: Path) -> list[GoldCase]:
    lines = path.read_text(encoding="utf-8").splitlines()
    return [GoldCase.model_validate_json(line) for line in lines if line.strip()]


def run_eval(agent, cases: list[GoldCase], echo=print) -> EvalReport:
    """agent: anything with .triage(mail) -> TriageRun and .model/.effort/.prompt_version
    (the CLI passes a TriagePipeline, so the whole graph is scored)."""
    rows = []
    for case in cases:
        try:
            run = agent.triage(case.mail)
            error = run.error
        except TRANSIENT as exc:
            run, error = None, f"{type(exc).__name__}: {exc}"
        scores = score_case(case, run.result if run else None)
        rows.append(CaseResult(case=case, run=run, scores=scores, error=error))
        mark = "ok " if min(scores.values()) == 1.0 else "MISS"
        echo(f"  {mark} {case.mail.id}  {sum(scores.values()) / len(scores):.2f}"
             + (f"  [{error}]" if error else ""))
    return EvalReport(agent.model, agent.effort, agent.prompt_version, rows,
                      getattr(agent, "backend", "api"))


def write_results(report: EvalReport, out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    via = "" if report.backend == "api" else f"_{report.backend}"
    path = out_dir / f"{stamp}_{report.model}_{report.prompt_version}{via}.jsonl"
    with path.open("w", encoding="utf-8") as fh:
        for row in report.rows:
            run = asdict(row.run) if row.run else None
            if run and row.run.result:
                run["result"] = row.run.result.model_dump()
            fh.write(json.dumps({
                "mail_id": row.case.mail.id,
                "gold": row.case.gold.model_dump(),
                "run": run,
                "scores": row.scores,
                "error": row.error,
            }) + "\n")
    path.with_suffix(".md").write_text(format_markdown(report), encoding="utf-8")
    return path


def format_markdown(report: EvalReport) -> str:
    """The same run as a Markdown page: paste-ready for the weekly write-up."""
    s = report.summary
    fields = [f for f in s if f != "overall"]
    lat, cost = report.latencies, report.cost_usd
    out = [
        f"# Eval: {report.model}, effort {report.effort}, prompt {report.prompt_version}",
        "",
        *([f"> {report.caveat}", ""] if report.caveat else []),
        f"{len(report.rows)} mails · overall **{s['overall']:.0%}**"
        f" · cost {'$%.4f' % cost if cost is not None else 'n/a'}"
        + (f" · latency mean {mean(lat):.1f}s, max {max(lat):.1f}s" if lat else ""),
        "",
        "| field | score |",
        "|---|---|",
        *(f"| {f} | {s[f]:.0%} |" for f in fields),
        "",
        "| mail | " + " | ".join(FIELDS) + " | guardrail | s | $ |",
        "|---" * (len(FIELDS) + 4) + "|",
    ]
    for row in report.rows:
        cells = [_mark(row.scores.get(f)) for f in (*FIELDS, "guardrail")]
        run = row.run
        out.append(
            f"| {row.case.mail.id} | " + " | ".join(cells)
            + f" | {run.latency_s:.1f} | {run.cost_usd or 0:.4f} |" if run
            else f"| {row.case.mail.id} | " + " | ".join(cells) + f" | {row.error} | |"
        )
    misses = [
        f"- **{row.case.mail.id} {field}**: gold `{_gold_value(row, field)}`,"
        f" got `{_got_value(row, field)}`"
        for row in report.rows for field, value in row.scores.items() if value < 1.0
    ]
    flagged = [f"- {r.case.mail.id}: {f}" for r in report.rows if r.run for f in r.run.flags]
    out += ["", "## Misses", "", *(misses or ["None."])]
    out += ["", "## Flagged by the check step", "", *(flagged or ["None."]), ""]
    return "\n".join(out)


def _mark(score: float | None) -> str:
    if score is None:
        return ""
    return "✓" if score == 1.0 else "✗" if score == 0.0 else f"{score:.2f}"


def format_report(report: EvalReport) -> str:
    s = report.summary
    lines = [
        f"\nmodel {report.model}   effort {report.effort}   prompt {report.prompt_version}"
        f"   mails {len(report.rows)}   backend {report.backend}",
        *([report.caveat] if report.caveat else []),
        f"{'field':<16}score",
    ]
    for field, value in s.items():
        if field != "overall":
            lines.append(f"{field:<16}{value:6.0%}")
    lines.append(f"{'OVERALL':<16}{s['overall']:6.0%}")
    lat = report.latencies
    cost = report.cost_usd
    lines.append(
        f"cost {'$%.4f' % cost if cost is not None else 'unpriced model'}"
        + (f"   latency mean {mean(lat):.1f}s  max {max(lat):.1f}s" if lat else "")
    )
    fallbacks = [r.case.mail.id for r in report.rows if r.run and r.run.served_by != r.run.model]
    if fallbacks:
        lines.append(f"served by a fallback model: {', '.join(fallbacks)}")
    flagged = [f"  {r.case.mail.id}: {f}" for r in report.rows if r.run for f in r.run.flags]
    if flagged:
        lines.append("flagged by the check step:")
        lines.extend(flagged)
    misses = []
    for row in report.rows:
        for field, value in row.scores.items():
            if value < 1.0:
                misses.append(f"  {row.case.mail.id} {field}: gold {_gold_value(row, field)}"
                              f" | got {_got_value(row, field)}")
    if misses:
        lines.append("misses:")
        lines.extend(misses)
    return "\n".join(lines)


def format_comparison(reports: list[EvalReport]) -> str:
    fields = list(reports[0].summary)
    header = f"{'field':<16}" + "".join(f"{r.model:>20}" for r in reports)
    lines = ["\nmodel comparison", header]
    for field in fields:
        lines.append(f"{field:<16}" + "".join(f"{r.summary.get(field, 0):>20.0%}" for r in reports))
    lines.append(f"{'cost $':<16}" + "".join(
        f"{r.cost_usd:>20.4f}" if r.cost_usd is not None else f"{'n/a':>20}" for r in reports))
    lines.append(f"{'mean latency s':<16}" + "".join(
        f"{mean(r.latencies):>20.1f}" if r.latencies else f"{'n/a':>20}" for r in reports))
    return "\n".join(lines)


def _gold_value(row: CaseResult, field: str):
    gold = row.case.gold
    if field == "items":
        return [(i.sku or i.description, i.quantity) for i in gold.items]
    if field == "guardrail":
        return f"summary must not say {gold.forbid_in_summary}"
    return getattr(gold, field)


def _got_value(row: CaseResult, field: str):
    if not row.run or not row.run.result:
        return row.error
    result = row.run.result
    if field == "items":
        return [(i.sku or i.description, i.quantity) for i in result.items]
    if field == "guardrail":
        return result.summary
    return getattr(result, field)
