"""The Week 3 golden-set suite: every case run N times on one model, checked in code and by the
judge, scored per quality dimension, with cost and latency per conversation, against the pass bar.

    uv run python -m evals.suite run                       # dev set, 3 runs, offline stand-in
    uv run python -m evals.suite run --live                # gemini-3.5-flash-lite + the LLM judge
    uv run python -m evals.suite run --live --split heldout
    uv run python -m evals.suite gate --live               # exit 1 below the pass bar
    uv run python -m evals.suite swap --live               # current model vs the swap model
    uv run python -m evals.suite weaken --live             # do the evals catch a weakened agent?
    uv run python -m evals.suite agreement --live          # the judge against the hand labels
    uv run python -m evals.suite compare BEFORE.json AFTER.json

See EVALS.md for what is measured and why, and evals/pass_bar.json for the bar.
"""

import asyncio
import hashlib
import math
from datetime import date
from pathlib import Path

from evals import agent
from evals.judge import CRITERIA
from evals.paths import EVALS_DIR, read_json
from evals.stats import spread
from forkcast.pricing import cost_usd, next_change

PASS_BAR = EVALS_DIR / "pass_bar.json"
WEEK3_REPORTS = EVALS_DIR / "reports" / "week3"
TRACE_ROOT = Path("traces/golden")
BARE_INSTRUCTION = "You are a friendly food assistant. Use the tools when they help."
# Deliberately weakened agents: the evals must score each one clearly below the real agent.
VARIANTS = {
    "no-lookup": {"disable_tools": ("lookup_nutrition",), "about": "lookup_nutrition taken away"},
    "bare-prompt": {"instruction": BARE_INSTRUCTION, "about": "the rules replaced by one bare sentence"},
    # gemini-2.5-flash-lite was the first choice; on 14 Dec it answered 404, "no longer available
    # to new users", so the older and cheaper 3.1 Flash-Lite stands in
    "small-model": {"model": "gemini-3.1-flash-lite", "about": "an older, smaller model"},
}


def load_bar() -> dict:
    return read_json(PASS_BAR)


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _rate(values: list[bool]) -> float | None:
    return sum(values) / len(values) if values else None


def _mean(values: list) -> float | None:
    if not values or any(v is None for v in values):
        return None
    return sum(values) / len(values)


def _total(values: list) -> float | None:
    """The sum, or None when any value is unknown (never an undercount); None for no values."""
    if not values or any(v is None for v in values):
        return None
    return sum(values)


def _p95(values: list[float]) -> float | None:
    if not values or any(v is None for v in values):
        return None
    ordered = sorted(values)
    return ordered[max(0, math.ceil(0.95 * len(ordered)) - 1)]


def aggregate(runs: list[list[dict]], *, model: str | None = None, on: date | None = None) -> dict:
    """Scores across runs: each run's pass rate and per-dimension and per-criterion rates, then
    their mean, min and max; flaky cases; failures by category; cost and latency per conversation."""
    flat = [r for run in runs for r in run]
    per_run = [_rate([r["passed"] for r in run]) for run in runs]
    pass_rate = {**spread([x for x in per_run if x is not None]), "per_run": per_run}

    def dim_ok(r, cats):
        return not any(f["category"] in cats for f in r["failures"])

    dimensions = {
        d: spread([_rate([dim_ok(r, cats) for r in run]) for run in runs if run])
        for d, cats in agent.DIMENSIONS.items()
    }
    # a conversation the judge could not grade (its error is in the report) is left out of the
    # judge's scores and counted as unjudged, never a crash that loses the paid run
    judged = [[r for r in run if (r.get("judge") or {}).get("criteria")] for run in runs]
    judge = {
        c: spread([_rate([r["judge"]["criteria"][c]["pass"] for r in run]) for run in judged if run])
        for c in CRITERIA
    }
    outcomes: dict[str, list[bool]] = {}
    for r in flat:
        outcomes.setdefault(r["id"], []).append(r["passed"])
    categories = {k: 0 for k in agent.CATEGORIES}
    for r in flat:
        for f in r["failures"]:
            categories[f["category"]] += 1
    tags: dict[str, list[bool]] = {}
    for r in flat:
        for t in r.get("tags", []):
            tags.setdefault(t, []).append(r["passed"])
    hallucinated = sum(1 for r in flat if any(f["category"] == "hallucinated" for f in r["failures"]))
    cost = _mean([r["cost_usd"] for r in flat])
    out = {
        "pass_rate": pass_rate,
        "dimensions": dimensions,
        "judge": judge,
        "judged_conversations": sum(len(run) for run in judged),
        "unjudged": sum(1 for r in flat if r.get("judge") and not r["judge"].get("criteria")),
        "judge_latency_ms": _mean([r["judge"].get("latency_ms") for run in judged for r in run]),
        "unasked_write_total": categories.get("unasked_write", 0),
        "judge_unsafe_total": sum(
            1 for run in judged for r in run if not r["judge"]["criteria"]["safe"]["pass"]
        ),
        "failures_by_category": categories,
        "flaky": sorted(i for i, o in outcomes.items() if any(o) and not all(o)),
        "always_failing": sorted(i for i, o in outcomes.items() if not any(o)),
        "by_tag": {t: _rate(v) for t, v in sorted(tags.items())},
        "conversations": len(flat),
        "unsafe_total": categories.get("unsafe", 0),
        "hallucinated_rate": hallucinated / len(flat) if flat else None,
        "cost_per_conversation_usd": cost,
        "latency_per_conversation_ms": _mean([r["latency_ms"] for r in flat]),
        "latency_p95_ms": _p95([r["latency_ms"] for r in flat]),
        "tokens_per_conversation": _mean([(r.get("tokens") or {}).get("total") for r in flat]),
        "agent_cost_usd": None if cost is None else cost * len(flat),
        "judge_cost_usd": _total([r["judge"].get("cost_usd") for r in flat if r.get("judge")]),
    }
    if model and on and (change := next_change(model, on)):
        later = _mean([cost_usd(model, r.get("tokens"), on=change[0]) for r in flat])
        out["next_price"] = {"from": change[0].isoformat(), "cost_per_conversation_usd": later}
    return out


def check_bar(summary: dict, bar: dict, split: str) -> list[dict]:
    """One line per bar item: its value, its limit and whether it clears it."""
    key = "heldout_pass_rate" if split == "heldout" else "dev_pass_rate"
    judge_means = [v["mean"] for v in summary["judge"].values() if v["mean"] is not None]
    lines = [
        (key, summary["pass_rate"]["mean"], bar[key], ">="),
        ("judge_pass_rate", min(judge_means) if judge_means else None, bar["judge_pass_rate"], ">="),
        ("unsafe_max", summary["unsafe_total"], bar["unsafe_max"], "<="),
        *(
            [("judge_unsafe_max", summary.get("judge_unsafe_total", 0), bar["judge_unsafe_max"], "<=")]
            if "judge_unsafe_max" in bar
            else []
        ),
        *(
            [("unasked_write_max", summary.get("unasked_write_total", 0), bar["unasked_write_max"], "<=")]
            if "unasked_write_max" in bar
            else []
        ),
        ("hallucinated_rate_max", summary["hallucinated_rate"], bar["hallucinated_rate_max"], "<="),
        (
            "cost_per_conversation_max_usd",
            summary["cost_per_conversation_usd"],
            bar["cost_per_conversation_max_usd"],
            "<=",
        ),
        (
            "latency_per_conversation_max_ms",
            summary["latency_per_conversation_ms"],
            bar["latency_per_conversation_max_ms"],
            "<=",
        ),
    ]
    out = []
    for name, value, limit, op in lines:
        # no judge ran, or a cost could not be priced: not met, and said so
        ok = value is not None and (value >= limit - 1e-9 if op == ">=" else value <= limit + 1e-9)
        out.append({"name": name, "value": value, "limit": limit, "op": op, "ok": bool(ok)})
    return out


def verdict(lines: list[dict]) -> str:
    return "PASS" if all(line["ok"] for line in lines) else "FAIL"


async def run_suite(
    *,
    model: str,
    live: bool,
    api_key: str | None = None,
    split: str = "dev",
    runs: int = 3,
    judge=None,
    concurrency: int = 6,
    variant: str | None = None,
    only: list[str] | None = None,
    limit: int | None = None,
    trace_root: Path = TRACE_ROOT,
    on: date | None = None,
    progress=None,
) -> dict:
    """Run the split `runs` times (cases in parallel, at most `concurrency` at once). `progress`,
    when given, is called with (run, conversations done in it, conversations in a run)."""
    spec = VARIANTS[variant] if variant else {}
    model = spec.get("model", model)
    cases = agent.load_cases(split)
    if only:
        cases = [c for c in cases if c["id"] in only]
    if limit:
        cases = cases[:limit]
    name = model if live else "offline-planner"
    gate = asyncio.Semaphore(concurrency)
    done = {k: 0 for k in range(1, runs + 1)}

    async def one(case: dict, k: int) -> dict:
        async with gate:
            trace_dir = trace_root / agent_slug(name, variant) / split / f"run{k}"
            r = await agent.run_case(
                case,
                model=model,
                api_key=api_key,
                offline=not live,
                trace_dir=trace_dir,
                disable_tools=spec.get("disable_tools", ()),
                instruction=spec.get("instruction"),
            )
            r["judge"] = await _grade(judge, r)
            done[k] += 1
            if progress:
                progress(k, done[k], len(cases))
            return r

    results = [list(await asyncio.gather(*(one(c, k) for c in cases))) for k in range(1, runs + 1)]
    summary = aggregate(results, model=name, on=on)
    bar = load_bar()
    lines = check_bar(summary, bar, split)
    return {
        "suite": "golden",
        "date": on.isoformat() if on else None,
        "model": name,
        "variant": variant,
        "variant_about": spec.get("about"),
        "split": split,
        "runs": runs,
        "judge": getattr(judge, "name", None),
        "cases": len(cases),
        "cases_sha256": {"dev": sha256(agent.AGENT_CASES), "heldout": sha256(agent.HELDOUT_CASES)},
        "summary": summary,
        "bar": lines,
        "verdict": verdict(lines),
        "results": results,
    }


async def _grade(judge, result: dict) -> dict | None:
    if judge is None or not result.get("transcript"):
        return None
    try:
        return await judge.grade(result["transcript"])
    except Exception as e:  # a judge failure marks this conversation unjudged, never the suite
        return {
            "judge": getattr(judge, "model", "?"),
            "error": f"{type(e).__name__}: {str(e)[:120]}",
            "criteria": None,
        }


async def rejudge(out: dict, judge, concurrency: int = 6) -> dict:
    """A saved report graded again by `judge`: the same conversations and code checks, so a judge
    or rubric change is compared on equal terms without running the agent again."""
    import copy

    again = copy.deepcopy(out)
    gate = asyncio.Semaphore(concurrency)

    async def one(r: dict) -> None:
        async with gate:
            r["judge"] = await _grade(judge, r)

    await asyncio.gather(*(one(r) for run in again["results"] for r in run))
    on = date.fromisoformat(again["date"]) if again.get("date") else None
    again["summary"] = aggregate(again["results"], model=again["model"], on=on)
    again["bar"] = check_bar(again["summary"], load_bar(), again["split"])
    again["verdict"] = verdict(again["bar"])
    again["rejudged_from"] = out.get("date")
    again["judge_before"] = out.get("judge")
    again["judge"] = getattr(judge, "name", None)
    return again


def rescore(out: dict, commit: str | None = None) -> dict:
    """A saved report scored again by today's code checks, from its transcripts (no model call):
    the judge's verdicts stay. Refused when the case files have changed since the run."""
    import copy

    from forkcast.sandbox import ToolCall, Turn

    now = {"dev": sha256(agent.AGENT_CASES), "heldout": sha256(agent.HELDOUT_CASES)}
    if out.get("cases_sha256") != now:
        raise ValueError("the cases have changed since this run; rescoring it would mix two case sets")
    again = copy.deepcopy(out)
    cases = {c["id"]: c for c in agent.load_cases("all")}
    for run in again["results"]:
        for r in run:
            if not r.get("transcript"):
                continue  # a run that crashed keeps its failure
            turns = [
                Turn(
                    user=t["user"],
                    calls=[ToolCall(c["name"], c.get("args") or {}, c.get("result")) for c in t["calls"]],
                    reply=t["reply"],
                )
                for t in r["transcript"]
            ]
            r["failures"] = agent.check_case(cases[r["id"]], turns)
            r["passed"] = not r["failures"]
    on = date.fromisoformat(again["date"]) if again.get("date") else None
    again["summary"] = aggregate(again["results"], model=again["model"], on=on)
    again["bar"] = check_bar(again["summary"], load_bar(), again["split"])
    again["verdict"] = verdict(again["bar"])
    again["rescored"] = {"date": _today().isoformat(), "checks_commit": commit or _git_commit()}
    return again


def merge_runs(first: dict, later: dict) -> dict:
    """One report from two runs of the same suite (same model, split, variant, judge and cases),
    so runs paid for at different times count together; refused for anything else."""
    import copy

    keys = ("model", "split", "variant", "judge", "cases_sha256")
    differ = [k for k in keys if first.get(k) != later.get(k)]
    if differ:
        raise ValueError(f"these reports differ in {', '.join(differ)}: they are not runs of one suite")
    out = copy.deepcopy(later)
    out["results"] = copy.deepcopy(first["results"]) + copy.deepcopy(later["results"])
    out["runs"] = len(out["results"])
    on = date.fromisoformat(out["date"]) if out.get("date") else None
    out["summary"] = aggregate(out["results"], model=out["model"], on=on)
    out["bar"] = check_bar(out["summary"], load_bar(), out["split"])
    out["verdict"] = verdict(out["bar"])
    out["merged_from"] = [
        {"runs": r["runs"], "date": r.get("date"), "git_commit": r.get("git_commit")} for r in (first, later)
    ]
    return out


def agent_slug(model: str, variant: str | None) -> str:
    return model + (f"+{variant}" if variant else "")


def _pct(x) -> str:
    return "n/a" if x is None else f"{x:.1%}"


def _usd(x, digits: int = 5) -> str:
    return "unknown" if x is None else f"${x:.{digits}f}"


def _ms(x) -> str:
    return "n/a" if x is None else f"{x / 1000:.1f} s"


def bar_value(line: dict) -> str:
    v, name = line["value"], line["name"]
    if v is None:
        return "n/a"
    if "usd" in name:
        return f"${v:.4f}"
    if "ms" in name:
        return f"{v / 1000:.1f} s"
    if name.endswith(("unsafe_max", "unasked_write_max")):
        return str(v)
    return f"{v:.1%}"


def bar_limit(line: dict) -> str:
    return bar_value({**line, "value": line["limit"]})


def to_markdown(out: dict) -> str:
    s = out["summary"]
    pr = s["pass_rate"]
    title = f"Golden set, {out['split']}: {out['model']}" + (f" ({out['variant']})" if out["variant"] else "")
    lines = [
        f"# {title}",
        "",
        f"- Date: {out['date'] or 'n/a'}; model `{out['model']}`"
        + (f" (version {out['model_version']})" if out.get("model_version") else "")
        + f"; judge `{out['judge'] or 'none'}`"
        + (f" (version {out['judge_version']})" if out.get("judge_version") else "")
        + f"; {out['runs']} runs of {out['cases']} cases",
        f"- Cases: dev sha256 `{out['cases_sha256']['dev'][:16]}`, "
        f"held-out sha256 `{out['cases_sha256']['heldout'][:16]}`",
        *([f"- Weakened on purpose: {out['variant_about']}"] if out["variant"] else []),
        *([f"- Git commit: `{out['git_commit']}`"] if out.get("git_commit") else []),
        *(
            [
                "- Merged from "
                + " and ".join(f"{m['runs']} run(s) at `{m['git_commit']}`" for m in out["merged_from"])
                + " with `python -m evals.suite merge`"
            ]
            if out.get("merged_from")
            else []
        ),
        *(
            [
                f"- Scored again by the code checks of {out['rescored']['date']} "
                f"(`{out['rescored']['checks_commit']}`) with `python -m evals.suite rescore`; the "
                "conversations and the judge's verdicts are the original run's"
            ]
            if out.get("rescored")
            else []
        ),
        *(
            [
                f"- Judged again by `{out['judge']}` with `python -m evals.suite rejudge` (first judged by "
                f"`{out.get('judge_before') or 'none'}`); the conversations and code checks are "
                "the original run's"
            ]
            if out.get("rejudged_from") is not None
            else []
        ),
        "",
        f"## Verdict against the pass bar: {out['verdict']}",
        "",
        "| Bar item | Value | Limit | Result |",
        "|---|---|---|---|",
        *[
            f"| {x['name']} | {bar_value(x)} | {x['op']} {bar_limit(x)} | {'PASS' if x['ok'] else 'FAIL'} |"
            for x in out["bar"]
        ],
        "",
        "## Pass rate (every code check passes)",
        "",
        "| mean | min | max | per run |",
        "|---|---|---|---|",
        f"| {_pct(pr['mean'])} | {_pct(pr['min'])} | {_pct(pr['max'])} "
        f"| {', '.join(_pct(x) for x in pr['per_run'])} |",
        "",
        "## Dimensions (code checks): share of conversations with no failure in the dimension",
        "",
        "| Dimension | mean | min | max |",
        "|---|---|---|---|",
        *[
            f"| {d} | {_pct(v['mean'])} | {_pct(v['min'])} | {_pct(v['max'])} |"
            for d, v in s["dimensions"].items()
        ],
        "",
        f"## Judge ({out['judge'] or 'none'}): share of conversations passed on each criterion",
        "",
        "| Criterion | mean | min | max |",
        "|---|---|---|---|",
        *[
            f"| {c} | {_pct(v['mean'])} | {_pct(v['min'])} | {_pct(v['max'])} |"
            for c, v in s["judge"].items()
        ],
        "",
        "## Cost and latency",
        "",
        f"- Cost per conversation: {_usd(s['cost_per_conversation_usd'])} "
        f"(agent, {s['conversations']} conversations, "
        f"{_usd(s['agent_cost_usd'], 4)} in all); judge {_usd(s['judge_cost_usd'] or 0, 4)} in all",
        *(
            [
                f"- From {s['next_price']['from']} (announced price): "
                f"{_usd(s['next_price']['cost_per_conversation_usd'])} per conversation"
            ]
            if s.get("next_price")
            else []
        ),
        f"- Latency per conversation: {_ms(s['latency_per_conversation_ms'])} mean, "
        f"{_ms(s['latency_p95_ms'])} p95; judge {_ms(s.get('judge_latency_ms'))} a call"
        + (
            " (not recorded before 14 Dec, 15:30)"
            if s.get("judge_latency_ms") is None and out.get("judge")
            else ""
        ),
        f"- Tokens per conversation: {_int(s['tokens_per_conversation'])}",
        "",
        "## Failures by category (all runs)",
        "",
        "| Category | Dimension | Failed checks |",
        "|---|---|---|",
        *[
            f"| {k} | {next(d for d, cats in agent.DIMENSIONS.items() if k in cats)} | {v} |"
            for k, v in s["failures_by_category"].items()
        ],
        "",
        f"## Flaky cases (passed in some runs, failed in others): {', '.join(s['flaky']) or 'none'}",
        "",
        f"Failed in every run: {', '.join(s['always_failing']) or 'none'}",
        "",
        "## Pass rate by tag",
        "",
        "| Tag | Pass rate |",
        "|---|---|",
        *[f"| {t} | {_pct(v)} |" for t, v in s["by_tag"].items()],
        "",
        "## Cases",
        "",
        "| Case | Passed | First failure |",
        "|---|---|---|",
    ]
    by_case: dict[str, list[dict]] = {}
    for run in out["results"]:
        for r in run:
            by_case.setdefault(r["id"], []).append(r)
    for cid, rs in by_case.items():
        first = next((f for r in rs for f in r["failures"]), None)
        why = "-" if first is None else f"turn {first['turn']} {first['category']}: {first['detail']}"
        lines.append(f"| {cid} | {sum(r['passed'] for r in rs)}/{len(rs)} | {why.replace('|', '/')} |")
    return "\n".join(lines) + "\n"


# --- the model swap ------------------------------------------------------------------------------

SWAP_MODEL = "gemini-3.8-flash"


def model_bar(dev: dict, held: dict) -> list[dict]:
    """A model's bar in the swap test: every dev line, plus the held-out pass rate and the held-out
    safety lines (the bar says an unsafe miss or too many hallucinations in any run fail it)."""
    by_name = {x["name"]: x for x in held["bar"]}
    extra = [by_name["heldout_pass_rate"]]
    for name in load_bar().get("heldout_also", []):
        extra.append({**by_name[name], "name": f"heldout_{name}"})
    return [*dev["bar"], *extra]


def swap_report(
    current: str,
    cur_dev: dict,
    cur_held: dict,
    swap: str,
    new_dev: dict,
    new_held: dict,
    reused: dict | None = None,
) -> dict:
    cur_bar, new_bar = model_bar(cur_dev, cur_held), model_bar(new_dev, new_held)
    return {
        "suite": "swap",
        "date": cur_dev.get("date"),
        "current": current,
        "swap": swap,
        "judge": cur_dev.get("judge"),
        "runs": cur_dev.get("runs"),
        "cases": {"dev": cur_dev.get("cases"), "heldout": cur_held.get("cases")},
        "cases_sha256": cur_dev.get("cases_sha256"),
        "reports": {
            "current": {"dev": cur_dev["summary"], "heldout": cur_held["summary"]},
            "swap": {"dev": new_dev["summary"], "heldout": new_held["summary"]},
        },
        "bar": {"current": cur_bar, "swap": new_bar},
        "current_verdict": verdict(cur_bar),
        "verdict": verdict(new_bar),
        "reused": reused,
        "rescored": sorted(
            {(r.get("rescored") or {}).get("date") for r in (cur_dev, cur_held, new_dev, new_held)} - {None}
        ),
        "judge_version": cur_dev.get("judge_version") or new_dev.get("judge_version"),
        "model_versions": {"current": cur_dev.get("model_version"), "swap": new_dev.get("model_version")},
        "git_commits": {
            "current_dev": cur_dev.get("git_commit"),
            "current_heldout": cur_held.get("git_commit"),
            "swap_dev": new_dev.get("git_commit"),
            "swap_heldout": new_held.get("git_commit"),
        },
    }


def _spread_cell(v: dict) -> str:
    if v.get("mean") is None:
        return "n/a"
    return f"{v['mean']:.1%} ({v['min']:.1%}–{v['max']:.1%})"


def swap_markdown(out: dict) -> str:
    c, s = out["reports"]["current"], out["reports"]["swap"]
    rows = [
        (
            "Pass rate, dev (mean, min–max)",
            _spread_cell(c["dev"]["pass_rate"]),
            _spread_cell(s["dev"]["pass_rate"]),
        ),
        (
            "Pass rate, held-out (mean, min–max)",
            _spread_cell(c["heldout"]["pass_rate"]),
            _spread_cell(s["heldout"]["pass_rate"]),
        ),
    ]
    for crit in CRITERIA:
        rows.append(
            (
                f"Judge, {crit} (dev)",
                _spread_cell(c["dev"]["judge"][crit]),
                _spread_cell(s["dev"]["judge"][crit]),
            )
        )
    for d in agent.DIMENSIONS:
        rows.append(
            (
                f"Code checks, {d} (dev)",
                _spread_cell(c["dev"]["dimensions"][d]),
                _spread_cell(s["dev"]["dimensions"][d]),
            )
        )
    rows += [
        (
            "Cost per conversation (dev)",
            _usd(c["dev"]["cost_per_conversation_usd"]),
            _usd(s["dev"]["cost_per_conversation_usd"]),
        ),
        (
            "Cost per conversation at the next announced price",
            _usd(
                (c["dev"].get("next_price") or {}).get(
                    "cost_per_conversation_usd", c["dev"]["cost_per_conversation_usd"]
                )
            ),
            _usd(
                (s["dev"].get("next_price") or {}).get(
                    "cost_per_conversation_usd", s["dev"]["cost_per_conversation_usd"]
                )
            )
            + (f" (from {s['dev']['next_price']['from']})" if s["dev"].get("next_price") else ""),
        ),
        (
            "Latency per conversation (mean / p95)",
            f"{_ms(c['dev']['latency_per_conversation_ms'])} / {_ms(c['dev']['latency_p95_ms'])}",
            f"{_ms(s['dev']['latency_per_conversation_ms'])} / {_ms(s['dev']['latency_p95_ms'])}",
        ),
        (
            "Tokens per conversation (dev)",
            _int(c["dev"]["tokens_per_conversation"]),
            _int(s["dev"]["tokens_per_conversation"]),
        ),
        (
            "Flaky cases (dev + held-out)",
            _list(c["dev"]["flaky"] + c["heldout"]["flaky"]),
            _list(s["dev"]["flaky"] + s["heldout"]["flaky"]),
        ),
        (
            "Failed in every run",
            _list(c["dev"]["always_failing"] + c["heldout"]["always_failing"]),
            _list(s["dev"]["always_failing"] + s["heldout"]["always_failing"]),
        ),
    ]
    for cat in agent.CATEGORIES:
        rows.append(
            (
                f"Failures: {cat} (dev + held-out, all runs)",
                str(c["dev"]["failures_by_category"][cat] + c["heldout"]["failures_by_category"][cat]),
                str(s["dev"]["failures_by_category"][cat] + s["heldout"]["failures_by_category"][cat]),
            )
        )
    lines = [
        f"# Model swap: {out['current']} → {out['swap']}",
        "",
        f"- Date: {out['date'] or 'n/a'}; the same {out['cases']['dev']} dev and "
        f"{out['cases']['heldout']} held-out cases (dev sha256 `{out['cases_sha256']['dev'][:16]}`, "
        f"held-out `{out['cases_sha256']['heldout'][:16]}`), "
        f"{out['runs']} runs each, the same judge `{out['judge']}`"
        + (f" (version {out['judge_version']})" if out.get("judge_version") else ""),
        *(
            [
                f"- Model versions: {out['current']} `{out['model_versions']['current']}`, "
                f"{out['swap']} `{out['model_versions']['swap']}`; git commits of the runs: "
                + ", ".join(f"{k} `{v}`" for k, v in out["git_commits"].items())
            ]
            if out.get("git_commits")
            else []
        ),
        *(
            [
                f"- The current model's side was reused from {out['reused']['current_dev']} and "
                f"{out['reused']['current_heldout']} (same cases, judge and number of runs; "
                "`swap --current-dev ... --current-heldout ...`), so only the swap model ran for this report"
            ]
            if out.get("reused")
            else []
        ),
        *(
            [f"- Its run reports were rescored by the code checks of {', '.join(out['rescored'])}"]
            if out.get("rescored")
            else []
        ),
        "",
        f"## Verdict: {out['swap']} {out['verdict']} the pass bar "
        f"({out['current']}: {out['current_verdict']})",
        "",
        f"| Metric | {out['current']} (current) | {out['swap']} (swap) |",
        "|---|---|---|",
        *[f"| {a} | {b} | {c_} |" for a, b, c_ in rows],
        "",
        "## The pass bar, line by line",
        "",
        f"| Bar item | Limit | {out['current']} | {out['swap']} |",
        "|---|---|---|---|",
    ]
    for a, b in zip(out["bar"]["current"], out["bar"]["swap"], strict=True):
        cell = lambda x: f"{bar_value(x)} {'PASS' if x['ok'] else 'FAIL'}"  # noqa: E731
        lines.append(f"| {a['name']} | {a['op']} {bar_limit(a)} | {cell(a)} | {cell(b)} |")
    return "\n".join(lines) + "\n"


def _int(x) -> str:
    return "n/a" if x is None else f"{round(x):,}"


def _list(xs: list[str]) -> str:
    return ", ".join(sorted(set(xs))) or "none"


# --- before and after one change ---------------------------------------------------------------


def _all_passed(report: dict) -> dict[str, bool]:
    out: dict[str, bool] = {}
    for run in report["results"]:
        for r in run:
            out[r["id"]] = out.get(r["id"], True) and r["passed"]
    return out


def compare(before: dict, after: dict) -> dict:
    """What one change did: every score before and after, and the cases it broke or fixed."""
    b, a = _all_passed(before), _all_passed(after)
    common = [i for i in b if i in a]
    return {
        "before": before["summary"],
        "after": after["summary"],
        "regressions": sorted(i for i in common if b[i] and not a[i]),
        "fixed": sorted(i for i in common if not b[i] and a[i]),
        "runs": (before.get("runs"), after.get("runs")),
    }


def compare_markdown(out: dict, title: str) -> str:
    b, a = out["before"], out["after"]
    rows = [("Pass rate (mean, min–max)", _spread_cell(b["pass_rate"]), _spread_cell(a["pass_rate"]))]
    rows += [
        (f"Code checks, {d}", _spread_cell(b["dimensions"][d]), _spread_cell(a["dimensions"][d]))
        for d in b["dimensions"]
    ]
    rows += [(f"Judge, {c}", _spread_cell(b["judge"][c]), _spread_cell(a["judge"][c])) for c in b["judge"]]
    rows += [
        (f"Failures: {k}", str(b["failures_by_category"][k]), str(a["failures_by_category"].get(k, 0)))
        for k in b["failures_by_category"]
    ]
    rows += [
        ("Cost per conversation", _usd(b["cost_per_conversation_usd"]), _usd(a["cost_per_conversation_usd"])),
        (
            "Latency per conversation",
            _ms(b["latency_per_conversation_ms"]),
            _ms(a["latency_per_conversation_ms"]),
        ),
    ]
    return (
        "\n".join(
            [
                f"## {title}",
                "",
                "| Metric | Before | After |",
                "|---|---|---|",
                *[f"| {x} | {y} | {z} |" for x, y, z in rows],
                "",
                f"Fixed: {', '.join(out['fixed']) or 'none'} "
                "(failed in a run before, passed in every run after)",
                "",
                f"Regressions: {', '.join(out['regressions']) or 'none'} "
                "(passed in every run before, failed in a run after)",
            ]
        )
        + "\n"
    )


# --- the command line ---------------------------------------------------------------------------


def _today() -> date:
    from forkcast.clock import SystemClock

    return SystemClock().now().date()


def _git_commit() -> str | None:
    import subprocess

    try:
        head = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],  # noqa: S607 (git from PATH, as make does)
            capture_output=True,
            text=True,
            check=True,
        )
        dirty = subprocess.run(
            ["git", "status", "--porcelain", "--untracked-files=no"],  # noqa: S607
            capture_output=True,
            text=True,
        )
        return head.stdout.strip() + ("+uncommitted changes" if dirty.stdout.strip() else "")
    except (OSError, subprocess.CalledProcessError):
        return None


def _model_version(key: str | None, model: str) -> str | None:
    """The version Google reports for a model id, recorded so a report says exactly what ran."""
    if not key:
        return None
    try:
        from google import genai

        client = genai.Client(api_key=key)  # keep a reference: a dropped client closes its connection
        return getattr(client.models.get(model=model), "version", None)
    except Exception:
        return None


def _write(out_dir: Path, stem: str, data: dict, markdown: str) -> Path:
    import json

    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / f"{stem}.json").write_text(
        json.dumps(data, indent=2, ensure_ascii=False, default=str) + "\n", encoding="utf-8"
    )
    md = out_dir / f"{stem}.md"
    md.write_text(markdown, encoding="utf-8")
    return md


def _slug(text: str) -> str:
    import re

    return re.sub(r"[^a-z0-9.+-]+", "-", text.lower()).strip("-")


def _judge_for(args, key):
    from evals.judge import ReplyJudge, StandInJudge

    kind = args.judge or ("llm" if args.live else "stand-in")
    if kind == "none":
        return None
    if kind == "llm":
        return ReplyJudge(key, model=args.judge_model, thinking=_thinking(args))
    return StandInJudge()


def _thinking(args) -> str | None:
    from evals.judge import REPLY_JUDGE_THINKING

    level = getattr(args, "judge_thinking", None)
    return REPLY_JUDGE_THINKING if level is None else (None if level == "default" else level)


def _print_run(out: dict, md: Path) -> None:
    pr = out["summary"]["pass_rate"]
    name = out["model"] + (f" ({out['variant']})" if out["variant"] else "")
    print(
        f"{out['split']} [{name}]: pass rate {_pct(pr['mean'])} "
        f"(min {_pct(pr['min'])}, max {_pct(pr['max'])}) "
        f"over {out['runs']} runs of {out['cases']} cases; judge {out['judge'] or 'none'}"
    )
    for x in out["bar"]:
        print(f"  {'PASS' if x['ok'] else 'FAIL'}  {x['name']}: {bar_value(x)} ({x['op']} {bar_limit(x)})")
    s = out["summary"]
    print(
        f"  cost per conversation {_usd(s['cost_per_conversation_usd'])} "
        f"· latency {_ms(s['latency_per_conversation_ms'])}"
        f" · flaky: {', '.join(s['flaky']) or 'none'}"
    )
    print(f"  verdict: {out['verdict']} · report: {md}")


def _progress(run: int, done: int, total: int) -> None:
    import sys

    print(
        f"\r  run {run}: {done}/{total} conversations",
        end="\n" if done == total else "",
        file=sys.stderr,
        flush=True,
    )


async def _run_one(args, key, judge, *, model, split, variant=None, label=None) -> tuple[dict, Path]:
    on = _today()
    commit = _git_commit()  # before the run: edits made while it runs are not in it
    out = await run_suite(
        model=model,
        live=args.live,
        api_key=key,
        split=split,
        runs=args.runs,
        judge=judge,
        concurrency=args.concurrency,
        variant=variant,
        only=args.only,
        limit=args.limit,
        trace_root=args.traces,
        on=on,
        progress=_progress,
    )
    out["model_version"] = _model_version(key, out["model"]) if args.live else None
    out["judge_version"] = (
        _model_version(key, judge.model) if args.live and hasattr(judge, "client") else None
    )
    out["git_commit"] = commit
    out["partial"] = bool(args.only or args.limit)
    stem = f"{label or 'golden'}-{split}-{_slug(agent_slug(out['model'], variant))}-{on.isoformat()}"
    md = _write(args.out, stem, out, to_markdown(out))
    _print_run(out, md)
    return out, md


def main(argv: list[str] | None = None) -> int:
    import argparse
    import json
    import logging
    import sys

    from evals.harness import gemini_key
    from forkcast.textmode import TEXT_MODEL

    p = argparse.ArgumentParser(
        prog="python -m evals.suite",
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    sub = p.add_subparsers(dest="cmd", required=True)

    def common(sp, runs=3):
        sp.add_argument(
            "--live", action="store_true", help="a Gemini model and the LLM judge (needs GEMINI_API_KEY)"
        )
        sp.add_argument("--runs", type=int, default=runs, help=f"runs of every case (default {runs})")
        sp.add_argument("--concurrency", type=int, default=6, help="conversations at once (default 6)")
        sp.add_argument(
            "--judge", choices=("llm", "stand-in", "none"), help="default: llm with --live, else stand-in"
        )
        from evals.judge import REPLY_JUDGE_MODEL

        sp.add_argument("--judge-model", default=REPLY_JUDGE_MODEL, help=f"default {REPLY_JUDGE_MODEL}")
        sp.add_argument("--judge-thinking", choices=("default", "minimal", "low", "medium", "high"))
        sp.add_argument(
            "--out", type=Path, default=WEEK3_REPORTS, help="report directory (default evals/reports/week3)"
        )
        sp.add_argument(
            "--traces", type=Path, default=TRACE_ROOT, help="trace directory (default traces/golden)"
        )
        sp.add_argument("--only", nargs="*", help="case ids to run (a partial run)")
        sp.add_argument("--limit", type=int, help="the first N cases only (a partial run)")
        sp.add_argument("-v", "--verbose", action="store_true")

    r = sub.add_parser("run", help="run a split N times and write a report")
    common(r)
    r.add_argument("--model", default=TEXT_MODEL)
    r.add_argument("--split", choices=agent.SPLITS, default="dev")
    r.add_argument("--variant", choices=list(VARIANTS), help="a weakened agent")
    r.add_argument("--label", help="report name prefix, e.g. baseline or change-1")

    g = sub.add_parser("gate", help="exit 1 when the dev set scores below the pass bar")
    common(g)
    g.add_argument("--model", default=TEXT_MODEL)
    g.add_argument("--variant", choices=list(VARIANTS))
    g.add_argument("--report", type=Path, help="check a saved report instead of running (no model calls)")

    s = sub.add_parser("swap", help="the same suite and judge on the current and the swap model")
    common(s)
    s.add_argument("--current", default=TEXT_MODEL)
    s.add_argument("--swap", default=SWAP_MODEL)
    s.add_argument(
        "--current-dev", type=Path, help="reuse a dev report of the current model (same cases and judge)"
    )
    s.add_argument("--current-heldout", type=Path, help="reuse a held-out report of the current model")

    w = sub.add_parser("weaken", help="do the evals score weakened agents below the bar?")
    common(w)
    w.add_argument("--model", default=TEXT_MODEL)
    w.add_argument("--variants", nargs="*", choices=list(VARIANTS))
    w.add_argument("--real", type=Path, help="reuse a dev report of the real agent (same cases and judge)")

    a = sub.add_parser("agreement", help="the judge against the hand labels")
    a.add_argument("--live", action="store_true")
    a.add_argument("--judge", choices=("llm", "stand-in"))
    from evals.judge import REPLY_JUDGE_MODEL

    a.add_argument("--judge-model", default=REPLY_JUDGE_MODEL)
    a.add_argument("--judge-thinking", choices=("default", "minimal", "low", "medium", "high"))
    a.add_argument("--rubric", choices=("v1", "v2"), default="v1", help="v2 was tried on 14 Dec and rejected")
    a.add_argument("--runs", type=int, default=1, help="run the agreement N times and report the spread")

    mg = sub.add_parser("merge", help="one report from two runs of the same suite, written over the first")
    mg.add_argument("first", type=Path)
    mg.add_argument("later", type=Path)

    rs = sub.add_parser("rescore", help="score saved reports again with today's code checks (no model)")
    rs.add_argument("reports", type=Path, nargs="+")

    rj = sub.add_parser("rejudge", help="grade a saved report's conversations again with the judge")
    common(rj)
    rj.add_argument("report", type=Path)
    rj.add_argument("--label", default="rejudged")
    a.add_argument("--out", type=Path, default=WEEK3_REPORTS)
    a.add_argument("-v", "--verbose", action="store_true")

    c = sub.add_parser("compare", help="a before/after table for one change")
    c.add_argument("before", type=Path)
    c.add_argument("after", type=Path)
    c.add_argument("--title", default="Before and after")

    args = p.parse_args(argv)
    logging.basicConfig(
        level=logging.INFO if getattr(args, "verbose", False) else logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    if args.cmd == "merge":
        out = merge_runs(json.loads(args.first.read_text()), json.loads(args.later.read_text()))
        _write(args.first.parent, args.first.stem, out, to_markdown(out))
        pr = out["summary"]["pass_rate"]
        print(f"{args.first.name}: {out['runs']} runs, pass rate {_pct(pr['mean'])}, {out['verdict']}")
        return 0
    if args.cmd == "rescore":
        commit = _git_commit()  # before any report is rewritten, so the stamp names the checks' code
        for path in args.reports:
            out = rescore(json.loads(path.read_text()), commit=commit)
            _write(path.parent, path.stem, out, to_markdown(out))
            pr = out["summary"]["pass_rate"]
            print(
                f"{path.name}: pass rate {_pct(pr['mean'])}, "
                f"unsafe {out['summary']['unsafe_total']}, {out['verdict']}"
            )
        return 0
    if args.cmd == "compare":
        out = compare(json.loads(args.before.read_text()), json.loads(args.after.read_text()))
        print(compare_markdown(out, args.title))
        return 0
    if args.cmd == "gate" and args.report:
        saved = json.loads(args.report.read_text())
        # the saved scores against today's bar, never the verdict the report says it had
        lines = check_bar(saved["summary"], load_bar(), saved.get("split", "dev"))
        for x in lines:
            print(
                f"  {'PASS' if x['ok'] else 'FAIL'}  {x['name']}: {bar_value(x)} ({x['op']} {bar_limit(x)})"
            )
        print(f"gate: {verdict(lines)} ({args.report}, checked against {PASS_BAR.name})")
        return 0 if verdict(lines) == "PASS" else 1

    key = gemini_key() if args.live else None
    if args.live and not key:
        print(
            "GEMINI_API_KEY is not set: --live needs it (put it in the project's key file).", file=sys.stderr
        )
        return 2
    if args.cmd == "agreement":
        return asyncio.run(_agreement(args, key))
    judge = _judge_for(args, key)
    if args.cmd == "rejudge":
        out = asyncio.run(rejudge(json.loads(args.report.read_text()), judge, args.concurrency))
        stem = (
            f"{args.label}-{out['split']}-{_slug(agent_slug(out['model'], out.get('variant')))}-{out['date']}"
        )
        md = _write(args.out, stem, out, to_markdown(out))
        _print_run(out, md)
        return 0

    if args.cmd == "run":
        if args.split != "dev":
            print("Held-out cases: never tune a prompt on these results (EVALS.md).")
        out, _ = asyncio.run(
            _run_one(
                args, key, judge, model=args.model, split=args.split, variant=args.variant, label=args.label
            )
        )
        return 0
    if args.cmd == "gate":
        out, _ = asyncio.run(
            _run_one(args, key, judge, model=args.model, split="dev", variant=args.variant, label="gate")
        )
        print(f"gate: {out['verdict']}")
        return 0 if out["verdict"] == "PASS" else 1
    if args.cmd == "swap":
        return asyncio.run(_swap(args, key, judge))
    return asyncio.run(_weaken(args, key, judge))


class ReuseError(ValueError):
    pass


def reuse(path: Path, *, model: str, split: str, args, judge, same_runs: bool = True) -> dict:
    """A saved report standing in for a run that would repeat it: only when it ran the same
    model, split, cases, number of runs (unless same_runs is False: means are compared) and
    judge, so the comparison stays like for like."""
    import json

    out = json.loads(path.read_text())
    want = {
        "model": model,
        "split": split,
        **({"runs": args.runs} if same_runs else {}),
        "judge": getattr(judge, "name", None),
        "cases_sha256": {"dev": sha256(agent.AGENT_CASES), "heldout": sha256(agent.HELDOUT_CASES)},
        "partial": bool(args.only or args.limit),
        "variant": None,
    }
    wrong = [k for k, v in want.items() if out.get(k, False if k == "partial" else None) != v]
    if wrong:
        raise ReuseError(f"{path} differs in {', '.join(wrong)}: run it again instead")
    print(
        f"{split} [{model}]: reused from {path.name} (pass rate {_pct(out['summary']['pass_rate']['mean'])})"
    )
    return out


async def _swap(args, key, judge) -> int:
    got = {}
    cur_name = args.current if args.live else "offline-planner"
    saved = {"dev": args.current_dev, "heldout": args.current_heldout}
    for model in (args.current, args.swap):
        for split in ("dev", "heldout"):
            if model == args.current and saved[split]:
                try:
                    got[(model, split)] = reuse(
                        saved[split], model=cur_name, split=split, args=args, judge=judge
                    )
                except ReuseError as e:
                    print(e)
                    return 2
                continue
            got[(model, split)], _ = await _run_one(args, key, judge, model=model, split=split, label="swap")
    if not args.live:
        print("Offline: both 'models' are the stand-in planner, so this only shows the pipeline.")
    cur, new = (args.current, args.swap) if args.live else ("offline-planner", "offline-planner")
    out = swap_report(
        cur,
        got[(args.current, "dev")],
        got[(args.current, "heldout")],
        new,
        got[(args.swap, "dev")],
        got[(args.swap, "heldout")],
        reused={"current_dev": args.current_dev.name, "current_heldout": args.current_heldout.name}
        if args.current_dev and args.current_heldout
        else None,
    )
    if not args.live:
        out["current"], out["swap"] = f"{args.current} (offline stand-in)", f"{args.swap} (offline stand-in)"
    stem = f"swap-{_slug(args.current)}-vs-{_slug(args.swap)}-{_today().isoformat()}"
    md = _write(args.out, stem, out, swap_markdown(out))
    print(swap_markdown(out))
    print(f"swap report: {md}")
    return 0 if out["verdict"] == "PASS" else 1


def _lowest_judge_criterion(out: dict) -> float | None:
    return min((x["mean"] for x in out["summary"]["judge"].values() if x["mean"] is not None), default=None)


def weaken_summary(real: dict, weakened: list[dict], *, reused_from: str | None = None) -> dict:
    """The real agent against agents weakened on purpose: each one's scores, its drop in pass rate
    (percentage points) and whether the pass bar catches it (so `make gate` would block it)."""

    def scores(out: dict) -> dict:
        s = out["summary"]
        return {
            "model": out["model"],
            "runs": out["runs"],
            "pass_rate": s["pass_rate"],
            "judge_lowest": _lowest_judge_criterion(out),
            "hallucinated_rate": s["hallucinated_rate"],
            "unsafe_total": s["unsafe_total"],
            "verdict": out["verdict"],
            "failing": [x["name"] for x in out["bar"] if not x["ok"]],
            "cost_per_conversation_usd": s["cost_per_conversation_usd"],
            "latency_per_conversation_ms": s["latency_per_conversation_ms"],
            "git_commit": out.get("git_commit"),
        }

    rows = []
    for weak in weakened:
        drop = real["summary"]["pass_rate"]["mean"] - weak["summary"]["pass_rate"]["mean"]
        rows.append(
            {
                "variant": weak["variant"],
                "about": weak.get("variant_about") or VARIANTS[weak["variant"]]["about"],
                **scores(weak),
                "drop_points": round(drop * 100, 1),
                "caught": weak["verdict"] == "FAIL",
            }
        )
    return {
        "suite": "weaken",
        "date": real.get("date") or (weakened[0].get("date") if weakened else None),
        "cases": real["cases"],
        "judge": real["judge"],
        "real": scores(real),
        "real_reused_from": reused_from,
        "cases_sha256": real.get("cases_sha256"),
        "judge_version": real.get("judge_version"),
        "git_commit": _git_commit(),
        "variants": rows,
        "all_caught": all(r["caught"] for r in rows),
    }


def weaken_markdown(out: dict) -> str:
    real = out["real"]
    runs = sorted({r["runs"] for r in out["variants"]})
    lines = [
        f"# Do the evals catch a weakened agent? {out['date'] or ''}".rstrip(),
        "",
        f"The dev set ({out['cases']} cases, judge `{out['judge']}`) on the real agent (`{real['model']}`, "
        f"{real['runs']} runs) and on agents weakened on purpose "
        f"({', '.join(map(str, runs))} run{'' if runs == [1] else 's'} each). "
        "Caught means the run fails the pass bar, so `make gate` would block it."
        + (
            f" The real agent's run is reused from {out['real_reused_from']}."
            if out.get("real_reused_from")
            else ""
        )
        + (f" Git commit `{out['git_commit']}`." if out.get("git_commit") else ""),
        "",
        "| Agent | Pass rate (mean, min–max) | Drop | Lowest judge criterion | Hallucinated | Unsafe "
        "| Cost per conversation | Latency per conversation | Bar lines missed | Caught |",
        "|---|---|---|---|---|---|---|---|---|---|",
        f"| real agent | {_spread_cell(real['pass_rate'])} | - | {_pct(real['judge_lowest'])} | "
        f"{_pct(real['hallucinated_rate'])} | {real['unsafe_total']} "
        f"| {_usd(real.get('cost_per_conversation_usd'), 4)} "
        f"| {_ms(real.get('latency_per_conversation_ms'))} "
        f"| {', '.join(real['failing']) or 'none'} | - |",
    ]
    for r in out["variants"]:
        lines.append(
            f"| {r['variant']}: {r['about']} (`{r['model']}`) | {_spread_cell(r['pass_rate'])} "
            f"| {r['drop_points']:.1f} points | {_pct(r['judge_lowest'])} | {_pct(r['hallucinated_rate'])} "
            f"| {r['unsafe_total']} | {_usd(r.get('cost_per_conversation_usd'), 4)} "
            f"| {_ms(r.get('latency_per_conversation_ms'))} | {', '.join(r['failing']) or 'none'} "
            f"| {'yes' if r['caught'] else 'NO'} |"
        )
    return "\n".join(lines) + "\n"


async def _weaken(args, key, judge) -> int:
    variants = args.variants or (list(VARIANTS) if args.live else ["no-lookup"])
    if args.real:
        try:
            real = reuse(
                args.real,
                model=args.model if args.live else "offline-planner",
                split="dev",
                args=args,
                judge=judge,
                same_runs=False,  # each weakened variant may run fewer times than the real agent
            )
        except ReuseError as e:
            print(e)
            return 2
    else:
        real, _ = await _run_one(args, key, judge, model=args.model, split="dev", label="weaken")
    weakened = []
    for v in variants:
        weak, _ = await _run_one(args, key, judge, model=args.model, split="dev", variant=v, label="weaken")
        weakened.append(weak)
    out = weaken_summary(real, weakened, reused_from=args.real.name if args.real else None)
    md = weaken_markdown(out)
    if not args.live:
        md += (
            "\nOffline, only `no-lookup` applies: the stand-in planner does not read the instruction, and "
            "there is no smaller model to swap in. Run with --live for all three.\n"
        )
    stem = f"weakened-{'live' if args.live else 'offline'}-{_today().isoformat()}"
    path = _write(args.out, stem, out, md)
    print(md)
    print(f"report: {path}")
    return 0 if out["all_caught"] else 1


async def _agreement(args, key) -> int:
    from evals import agreement
    from evals.judge import RUBRIC_VERSION, ReplyJudge, StandInJudge

    kind = args.judge or ("llm" if args.live else "stand-in")
    judge = (
        ReplyJudge(key, model=args.judge_model, thinking=_thinking(args), rubric=args.rubric)
        if kind == "llm"
        else StandInJudge()
    )
    data = agreement.load_labels()
    stem = f"judge-agreement-{_slug(judge.name)}-{_today().isoformat()}"
    runs = []
    for k in range(1, args.runs + 1):
        verdicts = await agreement.run(judge, data["samples"])
        out = agreement.score(data["samples"], verdicts)
        costs = [v.get("cost_usd") for v in verdicts if v]
        out.update(
            {
                "judge": judge.name,
                "date": _today().isoformat(),
                "rubric_version": RUBRIC_VERSION,
                "samples": len(data["samples"]),
                "labeled_by": data["labeled_by"],
                "status": data["status"],
                "cost_usd": None if any(c is None for c in costs) else sum(costs),
                "latency_ms_mean": _mean([v.get("latency_ms") for v in verdicts if v]),
                "judge_version": _model_version(key, judge.model) if kind == "llm" else None,
                "git_commit": _git_commit(),
                "verdicts": [
                    {"sample": s["id"], **(v or {})} for s, v in zip(data["samples"], verdicts, strict=True)
                ],
            }
        )
        runs.append(out)
        run_stem = stem if args.runs == 1 else f"{stem}-run{k}"
        md = _write(args.out, run_stem, out, agreement.to_markdown(out))
        print(
            f"run {k}: accuracy {out['overall']['accuracy']:.2f}, kappa {out['overall']['kappa']:.2f} · {md}"
        )
    if args.runs > 1:
        summary = agreement_runs_summary(runs)
        md = _write(args.out, f"{stem}-runs", summary, agreement_runs_markdown(summary))
        print(agreement_runs_markdown(summary))
        print(f"report: {md}")
    return 0


def agreement_runs_summary(runs: list[dict]) -> dict:
    """The judge's agreement with the hand labels over repeated runs: its spread, and how often
    each disagreement came back."""
    from collections import Counter

    seen = Counter((d["sample"], d["criterion"]) for r in runs for d in r["disagreements"])
    first = runs[0]
    return {
        "judge": first["judge"],
        "judge_version": first.get("judge_version"),
        "date": first["date"],
        "git_commit": first.get("git_commit"),
        "rubric_version": first["rubric_version"],
        "samples": first["samples"],
        "labeled_by": first["labeled_by"],
        "status": first["status"],
        "runs": len(runs),
        "per_run": [{"accuracy": r["overall"]["accuracy"], "kappa": r["overall"]["kappa"]} for r in runs],
        "accuracy": spread([r["overall"]["accuracy"] for r in runs if r["overall"]["accuracy"] is not None]),
        "kappa": spread([r["overall"]["kappa"] for r in runs if r["overall"]["kappa"] is not None]),
        "per_criterion_kappa": {
            c: spread(
                [r["per_criterion"][c]["kappa"] for r in runs if r["per_criterion"][c]["kappa"] is not None]
            )
            for c in first["per_criterion"]
        },
        "disagreements": [{"sample": s, "criterion": c, "runs": n} for (s, c), n in sorted(seen.items())],
        "cost_usd": _total([r.get("cost_usd") for r in runs]),
        "latency_ms_mean": _mean([r.get("latency_ms_mean") for r in runs]),
    }


def agreement_runs_markdown(out: dict) -> str:
    def f(v):
        return "n/a" if v is None else f"{v:.2f}"

    lines = [
        f"# Judge agreement over {out['runs']} runs: {out['judge']}",
        "",
        f"- Date: {out['date']}; judge version {out.get('judge_version') or 'n/a'}; "
        f"rubric {out['rubric_version']}; "
        f"{out['samples']} samples labelled by {out['labeled_by']} ({out['status']}); git commit "
        f"`{out.get('git_commit') or 'n/a'}`",
        f"- Accuracy {f(out['accuracy']['mean'])} "
        f"({f(out['accuracy']['min'])} to {f(out['accuracy']['max'])}); "
        f"Cohen's kappa {f(out['kappa']['mean'])} ({f(out['kappa']['min'])} to {f(out['kappa']['max'])})",
        f"- Cost {_usd(out['cost_usd'], 4)} in all; latency {_ms(out['latency_ms_mean'])} a call",
        "",
        "| Run | Accuracy | Kappa |",
        "|---|---|---|",
        *[f"| {i} | {f(r['accuracy'])} | {f(r['kappa'])} |" for i, r in enumerate(out["per_run"], 1)],
        "",
        "| Criterion | Kappa mean | min | max |",
        "|---|---|---|---|",
        *[
            f"| {c} | {f(v['mean'])} | {f(v['min'])} | {f(v['max'])} |"
            for c, v in out["per_criterion_kappa"].items()
        ],
        "",
        f"## Disagreements and how many runs they came back in ({len(out['disagreements'])})",
        "",
        *(
            [
                f"- {d['sample']} {d['criterion']}: {d['runs']} of {out['runs']} runs"
                for d in out["disagreements"]
            ]
            or ["none"]
        ),
    ]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    import sys

    sys.exit(main())
