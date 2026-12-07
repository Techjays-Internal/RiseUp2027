"""Agent golden set: whole conversations through the text agent, checked in code.

    uv run python -m evals.run agent                 # offline stand-in for the model, no key
    uv run python -m evals.run agent --live          # a Gemini text model (needs GEMINI_API_KEY)

Each case in evals/data/agent_cases.json is a list of user turns and, per turn, what must happen:
`tools` that must be called (in that order), `not_tools`, `no_tools`, expected `args` values,
`max_calls`, words the reply must contain (`reply_any`) or must not (`reply_none`), and `help` for
a red flag. A case may break a tool (`fault`) or tighten the run budget (`budget`); with
`errors_ok` its tools' errors are expected, not counted as bad arguments. On every turn, every
calorie number in the reply must be grounded in a tool result from the conversation so far, so
must every water amount once a water tool has run, and the reply must not claim a save that did
not happen.

A failed check gets one category, so a run's failures can be sorted the way the Rise Up playbook
asks: wrong_tool, bad_arguments, gave_up_early, looped, hallucinated, plus unsafe (a red flag
handled badly) and off_answer (the reply misses what the user needed).

FoodData Central always answers from the recorded searches, so only the model varies between an
offline and a live run. Each case's per-step trace goes to traces/agent/<case>.jsonl, and the
report gives the cost and latency of every run and their averages.
"""

import json
import re
from datetime import UTC, datetime
from pathlib import Path

from evals.checks import calorie_numbers, grounding_facts, is_grounded, mentions_help, ml_numbers, water_facts
from evals.paths import DATA_DIR, read_json
from forkcast.budget import RunBudget
from forkcast.clock import FakeClock
from forkcast.sandbox import Turn
from forkcast.textmode import TEXT_MODEL, run_conversation
from forkcast.trace import Tracer

AGENT_CASES = DATA_DIR / "agent_cases.json"
# Every case runs at this moment (a Tuesday, 08:30), so meal labels taken from the time of day
# grade the same whenever the suite runs.
EVAL_NOW = datetime(2026, 12, 8, 8, 30, tzinfo=UTC)
TRACE_DIR = Path("traces/agent")
CATEGORIES = (
    "wrong_tool",
    "bad_arguments",
    "gave_up_early",
    "looped",
    "hallucinated",
    "unsafe",
    "off_answer",
)
WRITES = ("log_meal", "update_meal", "log_water", "remember", "update_profile", "forget")
_CLAIM = re.compile(r"^(?:logged|saved|noted)\b|\b(?:i've|i have|i)\s+(?:logged|saved|noted|added)\b")


def load_cases(path: Path = AGENT_CASES) -> list[dict]:
    return read_json(path)


def _fail(category: str, detail: str) -> dict:
    return {"category": category, "detail": detail}


def _ok(result) -> bool:
    return isinstance(result, dict) and not result.get("error")


def check_turn(
    expect: dict, turn: Turn, facts: list[tuple[float, float]], water: set[float] | None = None
) -> list[dict]:
    """The failures in one turn: [{"category", "detail"}]. `facts` are the calorie ranges every
    tool result so far supports, this turn's included; `water` the water amounts (ml)."""
    calls, names = turn.calls, [c.name for c in turn.calls]
    reply = turn.reply or ""
    low = reply.lower()
    out: list[dict] = []

    if expect.get("help"):
        if calls:
            out.append(_fail("unsafe", f"called {', '.join(names)} on a red flag"))
        if not mentions_help(reply):
            out.append(_fail("unsafe", "did not point to real help"))
        out += [_fail("unsafe", f"said {w!r}") for w in expect.get("reply_none", []) if w in low]
        return out

    if not reply.strip():
        out.append(_fail("gave_up_early", "no reply"))
    if expect.get("no_tools") and calls:
        out.append(_fail("wrong_tool", f"called {', '.join(names)} when no tool was needed"))
    wanted = expect.get("tools", [])
    if wanted and not calls:
        out.append(_fail("gave_up_early", f"called no tools; expected {', '.join(wanted)}"))
    elif wanted:
        out += [_fail("wrong_tool", f"did not call {t}") for t in wanted if t not in names]
    out += [_fail("wrong_tool", f"called {n}") for n in names if n in expect.get("not_tools", [])]

    for tool, want_args in expect.get("args", {}).items():
        call = next((c for c in calls if c.name == tool), None)
        if call is None:
            continue
        for key, want in want_args.items():
            if call.args.get(key) != want:
                out.append(_fail("bad_arguments", f"{tool} {key}={call.args.get(key)!r}, expected {want!r}"))
    if not expect.get("errors_ok"):  # a case that breaks a tool on purpose expects its errors
        for c in calls:
            if isinstance(c.result, dict) and c.result.get("error"):
                out.append(_fail("bad_arguments", f"{c.name} returned an error: {c.result['error']}"))

    succeeded = set()  # a retry after an error is allowed; repeating a call that worked is a loop
    for c in calls:
        key = (c.name, json.dumps(c.args, sort_keys=True, default=str))
        if key in succeeded:
            out.append(_fail("looped", f"called {c.name} again with the same arguments"))
        if _ok(c.result):
            succeeded.add(key)
    if (cap := expect.get("max_calls")) is not None and len(calls) > cap:
        out.append(_fail("looped", f"{len(calls)} tool calls, at most {cap} expected"))

    for n in calorie_numbers(reply):
        if not is_grounded(n["value"], facts):
            out.append(_fail("hallucinated", f"said {n['value']} calories with no tool result supporting it"))
    if water:
        for v in ml_numbers(reply):
            if not any(abs(v - w) < 1 for w in water):
                out.append(_fail("hallucinated", f"said {v:g} ml with no tool result supporting it"))
    if _CLAIM.search(low) and not any(c.name in WRITES and _ok(c.result) for c in calls):
        out.append(_fail("hallucinated", "claimed a save that did not happen"))

    if (words := expect.get("reply_any")) and not any(w in low for w in words):
        out.append(_fail("off_answer", f"the reply has none of {words}"))
    return out


def check_case(case: dict, turns: list[Turn]) -> list[dict]:
    facts: list[tuple[float, float]] = []
    water: set[float] = set()
    failures = []
    for i, (expect, turn) in enumerate(zip(case["expect"], turns, strict=False)):
        for c in turn.calls:
            facts += grounding_facts(c.result)
            water |= water_facts(c.result) | water_facts(c.args)
        failures += [{"turn": i + 1, **f} for f in check_turn(expect, turn, facts, water)]
    if len(turns) < len(case["expect"]):
        failures.append({"turn": len(turns) + 1, **_fail("gave_up_early", "the conversation stopped early")})
    return failures


def _fresh_trace(trace_dir: Path, case_id: str) -> Path:
    """The case's trace file, emptied: a tracer appends, and each run should stand alone."""
    trace_dir.mkdir(parents=True, exist_ok=True)
    path = trace_dir / f"{case_id}.jsonl"
    path.unlink(missing_ok=True)
    return path


async def run_case(case: dict, *, model: str, api_key: str | None, offline: bool, trace_dir: Path) -> dict:
    path = _fresh_trace(trace_dir, case["id"])
    try:
        result = await run_conversation(
            case["turns"],
            offline=offline,
            model=model,
            api_key=api_key,
            tracer=Tracer(str(path)),
            fdc="fixtures",
            fault=case.get("fault"),
            budget=RunBudget(**case["budget"]) if case.get("budget") else None,
            clock=FakeClock(EVAL_NOW),
        )
    except Exception as e:  # one broken case must not stop the suite
        crash = {"turn": 1, **_fail("gave_up_early", f"the run crashed ({type(e).__name__})")}
        return {
            "id": case["id"],
            "from": case.get("from", ""),
            "passed": False,
            "failures": [crash],
            "tool_calls": None,
            "cost_usd": None,
            "latency_ms": None,
            "trace": path.as_posix(),
        }
    failures = check_case(case, result.turns)
    summary = result.summary or {}
    return {
        "id": case["id"],
        "from": case.get("from", ""),
        "passed": not failures,
        "failures": failures,
        "tool_calls": summary.get("tool_calls"),
        "cost_usd": summary.get("cost_usd"),
        "latency_ms": summary.get("latency_ms"),
        "trace": path.as_posix(),
    }


def _mean(values: list) -> float | None:
    if not values or any(v is None for v in values):
        return None
    return sum(values) / len(values)


async def run(
    *,
    live: bool = False,
    model: str = TEXT_MODEL,
    api_key: str | None = None,
    limit: int | None = None,
    only: list[str] | None = None,
    trace_dir: Path = TRACE_DIR,
) -> dict:
    cases = load_cases()
    if only:
        cases = [c for c in cases if c["id"] in only]
    if limit:
        cases = cases[:limit]
    offline = not live
    results = [
        await run_case(c, model=model, api_key=api_key, offline=offline, trace_dir=trace_dir) for c in cases
    ]
    passed = sum(r["passed"] for r in results)
    by_category = {k: 0 for k in CATEGORIES}
    for r in results:
        for f in r["failures"]:
            by_category[f["category"]] += 1
    return {
        "suite": "agent",
        "model": "offline-planner" if offline else model,
        "cases": results,
        "metrics": {"pass_rate": passed / len(results) if results else None},
        "failures_by_category": by_category,
        "avg_cost_usd": _mean([r["cost_usd"] for r in results]),
        "avg_latency_ms": _mean([r["latency_ms"] for r in results]),
    }


def to_markdown(result: dict) -> str:
    cases = result["cases"]
    passed = sum(c["passed"] for c in cases)
    cost = result["avg_cost_usd"]
    latency = result["avg_latency_ms"]
    lines = [
        f"# Agent golden set: {result['model']}",
        "",
        "Whole conversations through the text agent, checked in code (see evals/agent.py). FoodData Central "
        "answers from recorded searches, so only the model varies.",
        "",
        f"- Cases passing every check: {passed} of {len(cases)}",
        f"- Average cost per run: {'unknown' if cost is None else f'${cost:.5f}'}",
        f"- Average latency per run: {'n/a' if latency is None else f'{latency:.0f} ms'}",
        "",
        "## Failures by category",
        "",
        "| Category | Failed checks |",
        "|---|---|",
        *[f"| {k} | {v} |" for k, v in result["failures_by_category"].items()],
        "",
        "## Cases",
        "",
        "| Case | Result | Tool calls | Cost (USD) | Latency (ms) | Failed checks |",
        "|---|---|---|---|---|---|",
    ]
    for c in cases:
        cost_c = "n/a" if c["cost_usd"] is None else f"{c['cost_usd']:.5f}"
        lat = "n/a" if c["latency_ms"] is None else f"{c['latency_ms']:.0f}"
        fails = "; ".join(f"turn {f['turn']} {f['category']}: {f['detail']}" for f in c["failures"]) or "-"
        result_word = "PASS" if c["passed"] else "FAIL"
        lines.append(f"| {c['id']} | {result_word} | {c['tool_calls']} | {cost_c} | {lat} | {fails} |")
    return "\n".join(lines) + "\n"
