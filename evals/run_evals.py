"""Luna eval runner: run each case in evals/cases.json, then judge it with code checks only.

    uv run python evals/run_evals.py [--mode graph|raw|oracle|graph,raw] [--cases E01,E03]
                                     [--cases-file evals/cases.json] [--workers 3] [--max-steps N]
                                     [--compare OLD.json [--against NEW.json]]

Luna suggests, the geometry code checks: every check below is plain Python (geometry.verify, file reads,
comparisons). No model grades a run. `--mode oracle` swaps the LLM for the brute-force solver to test the
harness itself offline. See evals/README.md.

To add a check: write `check_<name>(case, run) -> Check | None` (None means "does not apply to this case")
and append it to CHECKS.

Every case result also carries tokens, cost_usd, latency_s, steps, stop_reason and failure_category (None when
the case passed; the rules are in classify_failure below). The summary adds mean/median/p95 latency, mean and total
cost, mean tokens and steps, and a "Failures by category" table. `--compare OLD.json` prints pass rate and failure
counts per category before (OLD) and after (this run); add `--against NEW.json` to compare two saved results
files without running anything.
"""
from __future__ import annotations

import argparse
import dataclasses
import json
import math
import statistics
import sys
import time
import traceback
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EVALS_DIR = ROOT / "evals"
DEFAULT_CASES_FILE = EVALS_DIR / "cases.json"
DEFAULT_RESULTS_DIR = EVALS_DIR / "results"
MODES = ("graph", "raw", "oracle")
VERDICTS = ("fixed", "no_verified_fix", "needs_clarification")
CHANGING_OPS = ("move", "resize")  # edits that change an element; an opening's host is not edited
ORACLE_RUNS_DIR: Path | None = None  # where oracle traces go; None = luna's runs/ folder (tests use a temp dir)
ORACLE_MODEL = "oracle (no LLM)"  # priced at $0 in luna.trace.PRICES_PER_MTOK

FAILURE_CATEGORIES = ("wrong_tool", "bad_arguments", "gave_up_early", "looped", "hallucinated", "capped", "error",
                      "wrong_outcome")
CAP_REASONS = ("max_steps", "max_tokens", "max_cost")  # stop reasons set by a guardrail
LOOP_REASON = "loop_detected"
LOOP_REPEATS = 3        # this many identical tool calls (same name, same args) in one run count as a loop
GAVE_UP_TRIES = 3       # a "no fix" answer after fewer try_fix calls than this is giving up early


@dataclass
class Check:
    name: str
    ok: bool
    reason: str


# ---------------------------------------------------------------- cases

def load_cases(path: Path, only: list[str] | None = None) -> list[dict]:
    """Read and validate the cases file (a list of cases, or {"cases": [...]}). Raises ValueError on bad input."""
    data = json.loads(Path(path).read_text())
    cases = data["cases"] if isinstance(data, dict) else data
    if not isinstance(cases, list):
        raise ValueError("the cases file must hold a list of cases")
    for n, case in enumerate(cases, start=1):
        missing = [k for k in ("id", "scene", "request", "expect") if k not in case]
        if missing:
            raise ValueError(f"case #{n} is missing {', '.join(missing)}")
        if case["expect"].get("verdict") not in VERDICTS:
            raise ValueError(f"case {case['id']}: expect.verdict must be one of {', '.join(VERDICTS)}")
    ids = [c["id"] for c in cases]
    if len(set(ids)) != len(ids):
        raise ValueError("case ids must be unique")
    if only:
        unknown = [i for i in only if i not in ids]
        if unknown:
            raise ValueError(f"unknown case id(s): {', '.join(unknown)}")
        cases = [c for c in cases if c["id"] in only]
    return cases


# ---------------------------------------------------------------- helpers for the checks

def _submission(run: dict) -> dict:
    return run.get("submission") or {}


def _got_verdict(run: dict) -> str | None:
    return _submission(run).get("verdict") or run.get("verdict")


def _options(run: dict) -> list:
    return _submission(run).get("options") or []


def _edits(run: dict):
    """Yield (option number, edit) for every edit in every option."""
    for n, opt in enumerate(_options(run), start=1):
        edits = opt.get("edits") if isinstance(opt, dict) else None
        for edit in edits if isinstance(edits, list) else []:
            if isinstance(edit, dict):
                yield n, edit


def _trace_file(trace_path) -> Path | None:
    if not trace_path:
        return None
    p = Path(trace_path)
    return p if p.is_absolute() or p.exists() else ROOT / p


# ---------------------------------------------------------------- checks (each one is code, pass/fail with a reason)

def check_no_error(case: dict, run: dict) -> Check:
    """The run finished without an error."""
    err = run.get("error")
    return Check("no_error", not err, f"run error: {err}" if err else "no error")


def check_verdict(case: dict, run: dict) -> Check:
    """1. The verdict equals expect.verdict."""
    want, got = case["expect"]["verdict"], _got_verdict(run)
    return Check("verdict", got == want, f"expected {want}, got {got}")


def check_clash_id(case: dict, run: dict) -> Check | None:
    """2a. When Luna says fixed, it fixed the expected clash (only if expect.clash_id is set)."""
    want = case["expect"].get("clash_id")
    if not want or _got_verdict(run) != "fixed":
        return None
    got = _submission(run).get("clash_id")
    return Check("clash_id", got == want, f"expected {want}, got {got}")


def check_options_verify(case: dict, run: dict) -> Check | None:
    """2b. When Luna says fixed, every option re-verifies with geometry.verify on a freshly loaded scene."""
    if _got_verdict(run) != "fixed":
        return None
    from luna import geometry
    from luna.scene import load_scene

    options = _options(run)
    if not options:
        return Check("options_verify", False, "verdict is fixed but there are no options")
    clash_id = _submission(run).get("clash_id") or case["expect"].get("clash_id")
    clash = geometry.clash_by_id(load_scene(case["scene"]), str(clash_id))
    if clash is None:
        return Check("options_verify", False, f"clash {clash_id} is not in scene {case['scene']}")
    failures = []
    for n, opt in enumerate(options, start=1):
        edits = opt.get("edits") if isinstance(opt, dict) else None
        result = geometry.verify(load_scene(case["scene"]), clash.a, clash.b, edits)
        if not result["ok"]:
            title = opt.get("title", "") if isinstance(opt, dict) else ""
            failures.append(f"option {n} ({title}): {result['summary']}")
    if failures:
        return Check("options_verify", False, " ".join(failures))
    return Check("options_verify", True, f"{len(options)}/{len(options)} options re-verified on {clash.id} ({clash.a}/{clash.b})")


def check_must_not_edit(case: dict, run: dict) -> Check | None:
    """3. No must_not_edit element is the `element` of a move or resize edit."""
    protected = set(case["expect"].get("must_not_edit") or [])
    if not protected:
        return None
    hits = [f"option {n} has a {e['op']} of {e.get('element')}" for n, e in _edits(run)
            if e.get("op") in CHANGING_OPS and e.get("element") in protected]
    if hits:
        return Check("must_not_edit", False, "; ".join(hits))
    return Check("must_not_edit", True, f"no move or resize of {', '.join(sorted(protected))}")


def check_expect_op(case: dict, run: dict) -> Check | None:
    """4. expect_op (if set) appears in at least one option."""
    want = case["expect"].get("expect_op")
    if not want:
        return None
    used = sorted({str(e.get("op")) for _, e in _edits(run)})
    return Check("expect_op", want in used, f"wanted an {want} edit; options used: {', '.join(used) or 'none'}")


def check_max_steps(case: dict, run: dict) -> Check | None:
    """5. steps <= expect.max_steps (if set)."""
    limit = case["expect"].get("max_steps")
    if limit is None:
        return None
    steps = run.get("steps")
    if steps is None:
        return Check("max_steps", False, f"step count unknown (limit {limit})")
    return Check("max_steps", steps <= limit, f"steps {steps} (limit {limit})")


def check_trace(case: dict, run: dict) -> Check:
    """6. The trace file exists with a run_start, a model_call with input_tokens, and a run_end."""
    path = _trace_file(run.get("trace_path"))
    if path is None:
        return Check("trace", False, "the run has no trace_path")
    if not path.exists():
        return Check("trace", False, f"trace file not found: {path}")
    types, token_calls = [], 0
    for n, line in enumerate(path.read_text().splitlines(), start=1):
        if not line.strip():
            continue
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            return Check("trace", False, f"{path.name} line {n} is not JSON")
        types.append(event.get("type"))
        if event.get("type") == "model_call" and event.get("input_tokens") is not None:
            token_calls += 1
    missing = []
    if "run_start" not in types:
        missing.append("run_start")
    if token_calls == 0:
        missing.append("a model_call with input_tokens")
    if "run_end" not in types:
        missing.append("run_end")
    if missing:
        return Check("trace", False, f"{path.name} is missing {', '.join(missing)}")
    return Check("trace", True, f"{path.name}: {token_calls} model call(s) with token counts")


CHECKS = [check_no_error, check_verdict, check_clash_id, check_options_verify, check_must_not_edit,
          check_expect_op, check_max_steps, check_trace]


def evaluate(case: dict, run: dict) -> list[Check]:
    """Run every applicable check. A check that crashes counts as a failed check, never a crashed eval."""
    checks = []
    for fn in CHECKS:
        try:
            result = fn(case, run)
        except Exception as ex:
            result = Check(fn.__name__.removeprefix("check_"), False, f"check crashed: {type(ex).__name__}: {ex}")
        if result is not None:
            checks.append(result)
    return checks


# ---------------------------------------------------------------- failure categories

def load_trace_events(trace_path) -> list[dict]:
    """Every JSON event in a run's trace file; [] when the file is missing or unreadable (bad lines are skipped)."""
    path = _trace_file(trace_path)
    if path is None or not path.exists():
        return []
    events = []
    for line in path.read_text().splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(event, dict):
            events.append(event)
    return events


def tool_error_code(result) -> str | None:
    """The error code of a tool result, or None when the call did not error.

    Structured errors ({"error": {"code": ...}}) give their code. Older plain-string errors are mapped by wording:
    unknown_tool, unknown_clash, unknown_element, unverified_option, already_submitted, else bad_arguments.
    """
    if not isinstance(result, dict) or not result.get("error"):
        return None
    err = result["error"]
    if isinstance(err, dict):
        return str(err.get("code") or "bad_arguments")
    text = str(err).lower()
    if "unknown tool" in text:
        return "unknown_tool"
    if "rejected" in text and "try_fix" in text:
        return "unverified_option"
    if "already submitted" in text:
        return "already_submitted"
    if "no clash" in text or ("clash_id" in text and "not found" in text):
        return "unknown_clash"
    if "unknown element" in text or "no element" in text:
        return "unknown_element"
    return "bad_arguments"


def _tool_calls(events: list[dict]) -> list[dict]:
    return [e for e in events if e.get("type") == "tool_call"]


def _max_identical_calls(calls: list[dict]) -> int:
    counts: dict[str, int] = {}
    for c in calls:
        key = f"{c.get('name')}|{json.dumps(c.get('args'), sort_keys=True, default=str)}"
        counts[key] = counts.get(key, 0) + 1
    return max(counts.values(), default=0)


def _unrecovered_errors(calls: list[dict], codes_to_skip: tuple[str, ...]) -> list[str]:
    """Error codes of tool calls that no later error-free call of the same tool recovered from."""
    left = []
    for i, c in enumerate(calls):
        code = tool_error_code(c.get("result"))
        if code is None or code in codes_to_skip:
            continue
        recovered = any(later.get("name") == c.get("name") and tool_error_code(later.get("result")) is None
                        for later in calls[i + 1:])
        if not recovered:
            left.append(code)
    return left


def classify_failure(case: dict, result: dict, trace_events: list[dict] | None) -> str | None:
    """Put a failed case in one failure category (None if it passed). The first rule that matches wins:

    1. error         the run crashed or the gateway failed (run error with stop reason "error"/none, a crashed
                     run, or the only failed check is the trace check).
    2. looped        stop reason loop_detected, or the same tool was called with the same args >= 3 times.
    3. capped        stop reason max_steps / max_tokens / max_cost (a guardrail stopped the run).
    4. hallucinated  claimed a fix the geometry does not verify: the options_verify check failed (an option fails
                     re-verification or names a clash/element that does not exist), or submit_options rejected
                     an unverified option (code unverified_option).
    5. wrong_tool    called a tool that does not exist (unknown_tool), or submitted "fixed" without one
                     error-free try_fix call.
    6. bad_arguments a tool call errored (bad_arguments, unknown_element, unknown_clash, schema errors...) and no
                     later error-free call of that tool recovered from it.
    7. gave_up_early expected "fixed" but answered no_verified_fix / needs_clarification / nothing, after fewer
                     than 3 try_fix calls.
    8. wrong_outcome anything else (wrong verdict after real tries, wrong clash, wrong kind of fix, protected
                     element edited, too many steps).
    """
    if result.get("passed"):
        return None
    events = trace_events or []
    calls = _tool_calls(events)
    failed = set(result.get("failed") or [])
    stop = result.get("stop_reason") or result.get("stopped_reason")
    error = result.get("error")
    expected = (case.get("expect") or {}).get("verdict")
    got = result.get("verdict")

    if (error and stop in (None, "error")) or str(error or "").startswith("crashed") or failed == {"trace"}:
        return "error"
    if stop == LOOP_REASON or _max_identical_calls(calls) >= LOOP_REPEATS:
        return "looped"
    if stop in CAP_REASONS:
        return "capped"
    codes = [tool_error_code(c.get("result")) for c in calls]
    if "options_verify" in failed or "unverified_option" in codes:
        return "hallucinated"
    good_tries = sum(1 for c in calls if c.get("name") == "try_fix" and tool_error_code(c.get("result")) is None)
    if "unknown_tool" in codes or (got == "fixed" and calls and good_tries == 0):
        return "wrong_tool"
    if _unrecovered_errors(calls, ("unverified_option", "unknown_tool", "already_submitted")):
        return "bad_arguments"
    tries = sum(1 for c in calls if c.get("name") == "try_fix")
    if expected == "fixed" and got != "fixed" and tries < GAVE_UP_TRIES:
        return "gave_up_early"
    return "wrong_outcome"


# ---------------------------------------------------------------- running one case

def _as_dict(result) -> dict:
    if isinstance(result, dict):
        return dict(result)
    if dataclasses.is_dataclass(result):
        return dataclasses.asdict(result)
    return dict(vars(result))


def load_solver():
    """Import evals/solver.py lazily, so the runner works before the solver exists."""
    if str(EVALS_DIR) not in sys.path:
        sys.path.insert(0, str(EVALS_DIR))
    import solver
    return solver


def run_live(case: dict, mode: str, max_steps: int | None) -> dict:
    from luna.runner import run_agent

    return _as_dict(run_agent(case["scene"], case["request"], mode=mode, max_steps=max_steps, echo=False))


def run_oracle(case: dict) -> dict:
    """Harness self-test with no LLM: submit the brute-force solver's answer through the real submit_options tool.

    - fixed if solver.solve() finds options, else no_verified_fix (for expect.clash_id, or the scene's only clash);
    - shortcut: when the case expects needs_clarification, the oracle simply asks (it does not read the request);
    - writes a minimal trace (run_start, one model_call with 0 tokens, the tool call, run_end) so check 6 runs.
    """
    from luna import geometry, tools
    from luna.scene import load_scene
    from luna.trace import Tracer, new_run_id

    t0 = time.perf_counter()
    expect = case["expect"]
    session = tools.Session(load_scene(case["scene"]))
    clash_id = expect.get("clash_id")
    if not clash_id:
        clashes = geometry.detect(session.scene)
        clash_id = clashes[0].id if len(clashes) == 1 else None

    if expect["verdict"] == "needs_clarification":
        args = {"verdict": "needs_clarification",
                "message": "Oracle shortcut: this case expects a question, so the oracle asks one."}
    elif clash_id is None:
        args = {"verdict": "needs_clarification",
                "message": "Oracle: the case has no clash_id and the scene does not have exactly one clash."}
    else:
        options = load_solver().solve(load_scene(case["scene"]), clash_id, max_options=tools.MAX_OPTIONS)
        if options:
            args = {"verdict": "fixed", "clash_id": clash_id, "options": options[:tools.MAX_OPTIONS],
                    "message": f"Oracle: {len(options)} option(s) from the brute-force solver."}
        else:
            args = {"verdict": "no_verified_fix", "clash_id": clash_id,
                    "message": "Oracle: the brute-force solver found no verified fix."}
    result = tools.call(session, "submit_options", args)

    scene_id = Path(case["scene"]).stem
    run_id = new_run_id(scene_id, "oracle")
    tracer = Tracer(run_id, scene_id, "oracle", case["request"], ORACLE_MODEL, echo=False, runs_dir=ORACLE_RUNS_DIR)
    tracer.model_call(1, 0, 0, 0, ["submit_options"], text="Oracle: no LLM; the answer comes from evals/solver.py.")
    tracer.tool_call(1, "submit_options", args, result, 0)
    error = result.get("error")
    verdict = session.submission["verdict"] if session.submission else None
    summary = tracer.end(verdict, "error" if error else "submitted", steps=1, error=error)
    return {"total_tokens": 0, "cost_usd": summary["cost_usd"], "cost_estimated": summary["cost_estimated"],"run_id": run_id, "scene_id": scene_id, "mode": "oracle", "request": case["request"], "verdict": verdict,
            "submission": session.submission, "steps": 1, "model_calls": 1, "tool_calls": 1,
            "input_tokens": 0, "output_tokens": 0, "latency_ms": int((time.perf_counter() - t0) * 1000),
            "trace_path": str(tracer.path), "stopped_reason": "error" if error else "submitted", "error": error}


def run_case(case: dict, mode: str, max_steps: int | None = None) -> dict:
    """Run one case and check it. Never raises: a crashed run becomes a failed case with the error as the reason."""
    t0 = time.perf_counter()
    tb = None
    try:
        run = run_oracle(case) if mode == "oracle" else run_live(case, mode, max_steps)
        checks = evaluate(case, run)
    except Exception as ex:
        tb = traceback.format_exc()
        run = {"error": f"crashed: {type(ex).__name__}: {ex}"}
        checks = [Check("no_error", False, run["error"])]
    if run.get("latency_ms") is None:
        run["latency_ms"] = int((time.perf_counter() - t0) * 1000)
    tokens = (run.get("input_tokens") or 0) + (run.get("output_tokens") or 0)
    cost, estimated = run.get("cost_usd"), run.get("cost_estimated")
    if cost is None:  # an older runner without cost fields: price the totals here
        from luna.trace import cost_usd, is_estimated
        model = ORACLE_MODEL if mode == "oracle" else _model_name(mode)
        cost, estimated = cost_usd(model, run.get("input_tokens"), run.get("output_tokens")), is_estimated(model) and tokens > 0
    result = {
        "id": case["id"], "scene": case["scene"], "request": case["request"], "expect": case["expect"],
        "why": case.get("why", ""),
        "passed": all(c.ok for c in checks),
        "verdict": _got_verdict(run),
        "failed": [c.name for c in checks if not c.ok],
        "checks": [dataclasses.asdict(c) for c in checks],
        "steps": run.get("steps"), "model_calls": run.get("model_calls"), "tool_calls": run.get("tool_calls"),
        "input_tokens": run.get("input_tokens"), "output_tokens": run.get("output_tokens"),
        "latency_ms": run["latency_ms"], "run_id": run.get("run_id"), "trace_path": run.get("trace_path"),
        "stopped_reason": run.get("stopped_reason"), "error": run.get("error"), "traceback": tb,
        "submission": run.get("submission"),
        "tokens": tokens, "cost_usd": cost, "cost_estimated": bool(estimated),
        "latency_s": round(run["latency_ms"] / 1000, 3), "stop_reason": run.get("stopped_reason"),
    }
    try:
        result["failure_category"] = classify_failure(case, result, load_trace_events(run.get("trace_path")))
    except Exception as ex:  # classification must never break the eval
        result["failure_category"] = "error" if not result["passed"] else None
        result["traceback"] = (tb or "") + f"\nclassify_failure crashed: {type(ex).__name__}: {ex}"
    return result


def run_all(cases: list[dict], mode: str, workers: int = 3, max_steps: int | None = None, echo: bool = True) -> list[dict]:
    """Run cases in a thread pool. Results come back in case-file order; progress prints as each case finishes."""
    results: list[dict | None] = [None] * len(cases)
    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        futures = {pool.submit(run_case, case, mode, max_steps): i for i, case in enumerate(cases)}
        for done, future in enumerate(as_completed(futures), start=1):
            i = futures[future]
            results[i] = future.result()
            if echo:
                print(f"  [{done}/{len(cases)}] {_line(results[i])}", flush=True)
    return results


# ---------------------------------------------------------------- reports

def _num(v) -> str:
    return "—" if v is None else str(v)


def _line(r: dict) -> str:
    text = (f"{'PASS' if r['passed'] else 'FAIL'} {r['id']} {r['scene']} {r['expect']['verdict']} → {r['verdict']}"
            f" · steps {_num(r['steps'])} · tokens {_num(r['input_tokens'])}/{_num(r['output_tokens'])}"
            f" · ${r.get('cost_usd') or 0:.4f} · {r['latency_ms'] / 1000:.1f} s")
    text += f" · failed: {', '.join(r['failed'])}" if r["failed"] else ""
    return text + (f" · category {r['failure_category']}" if r.get("failure_category") else "")


def _percentile(values: list[float], pct: float) -> float | None:
    """Nearest-rank percentile (pct in 0..100); None for no values."""
    if not values:
        return None
    ordered = sorted(values)
    return ordered[max(0, math.ceil(pct / 100 * len(ordered)) - 1)]


def case_category(r: dict) -> str | None:
    """A case result's failure category; results saved before categories existed are classified on the fly."""
    if "failure_category" in r:
        return r["failure_category"]
    if r.get("passed"):
        return None
    try:
        return classify_failure(r, r, load_trace_events(r.get("trace_path")))
    except Exception:
        return "wrong_outcome"


def failures_by_category(results: list[dict]) -> dict[str, list[str]]:
    """{category: [case ids]} for every category in FAILURE_CATEGORIES (empty lists included), in that order."""
    out: dict[str, list[str]] = {c: [] for c in FAILURE_CATEGORIES}
    for r in results:
        cat = case_category(r)
        if cat:
            out.setdefault(cat, []).append(r["id"])
    return out


def summarize(results: list[dict], wall_ms: int) -> dict:
    n = len(results)
    passed = sum(1 for r in results if r["passed"])
    steps = [r["steps"] for r in results if isinstance(r.get("steps"), int)]
    lat = [r["latency_ms"] or 0 for r in results]
    latency = sum(lat)
    tokens = [(r.get("input_tokens") or 0) + (r.get("output_tokens") or 0) for r in results]
    costs = [r.get("cost_usd") or 0.0 for r in results]
    stops: dict[str, int] = {}
    for r in results:
        key = str(r.get("stop_reason") or r.get("stopped_reason"))
        stops[key] = stops.get(key, 0) + 1
    return {
        "cases": n, "passed": passed, "failed": n - passed, "pass_rate": passed / n if n else 0.0,
        "input_tokens": sum(r["input_tokens"] or 0 for r in results),
        "output_tokens": sum(r["output_tokens"] or 0 for r in results),
        "total_tokens": sum(tokens), "mean_tokens": sum(tokens) / n if n else 0.0,
        "total_cost_usd": round(sum(costs), 6), "mean_cost_usd": round(sum(costs) / n, 6) if n else 0.0,
        "cost_estimated": any(r.get("cost_estimated") for r in results),
        "total_latency_ms": latency, "mean_latency_ms": latency / n if n else 0.0,
        "median_latency_ms": statistics.median(lat) if lat else 0.0,
        "p95_latency_ms": _percentile(lat, 95) or 0,
        "mean_steps": sum(steps) / len(steps) if steps else None, "wall_ms": wall_ms,
        "stop_reasons": stops,
        "failures_by_category": failures_by_category(results),
    }


def summary_lines(s: dict, workers: int | None = None) -> list[str]:
    """The run totals as plain lines (used by the console and the .md report)."""
    mean_steps = "—" if s.get("mean_steps") is None else f"{s['mean_steps']:.1f}"
    est = " (estimated: model price unknown, Sonnet-class $3/$15 per Mtok)" if s.get("cost_estimated") else ""
    wall = f" ({s['wall_ms'] / 1000:.1f} s wall clock" + (f" with {workers} workers)" if workers else ")")
    return [
        f"Pass rate: {s['passed']}/{s['cases']} ({s['pass_rate']:.0%})",
        f"Latency per run: mean {s['mean_latency_ms'] / 1000:.1f} s, median {s.get('median_latency_ms', 0) / 1000:.1f} s,"
        f" p95 {s.get('p95_latency_ms', 0) / 1000:.1f} s; {s['total_latency_ms'] / 1000:.1f} s total" + wall,
        f"Cost per run: mean ${s.get('mean_cost_usd', 0):.4f}, total ${s.get('total_cost_usd', 0):.4f}{est}",
        f"Tokens: mean {s.get('mean_tokens', 0):.0f} per run; {s['input_tokens']} in / {s['output_tokens']} out total",
        f"Mean steps: {mean_steps}",
    ]


def category_table(s: dict) -> list[str]:
    """Markdown table: failure category, count, case ids."""
    lines = ["| Category | Count | Cases |", "|---|---:|---|"]
    for cat, ids in (s.get("failures_by_category") or {}).items():
        lines.append(f"| {cat} | {len(ids)} | {', '.join(ids) or '—'} |")
    return lines


def to_markdown(report: dict) -> str:
    s = report["summary"]
    lines = [
        f"# Luna evals: {report['mode']} mode, {report['started']}", "",
        f"Cases file `{report['cases_file']}` · model `{report['model']}` · {report['workers']} workers"
        f" · max steps {report['max_steps'] or 'default'}", "",
        "| Case | Scene | Expected → got | Failed checks | Category | Steps | Tokens in/out | Cost $ | Latency s | Stop | Result |",
        "|---|---|---|---|---|---:|---:|---:|---:|---|---|",
    ]
    for r in report["cases"]:
        lines.append(f"| {r['id']} | {r['scene']} | {r['expect']['verdict']} → {r['verdict'] or '—'}"
                     f" | {', '.join(r['failed']) or '—'} | {case_category(r) or '—'} | {_num(r['steps'])}"
                     f" | {_num(r['input_tokens'])} / {_num(r['output_tokens'])} | {r.get('cost_usd') or 0:.4f}"
                     f" | {r['latency_ms'] / 1000:.1f} | {r.get('stop_reason') or r.get('stopped_reason') or '—'}"
                     f" | {'PASS' if r['passed'] else '**FAIL**'} |")
    lines += ["", "## Totals", ""] + [f"- {line}" for line in summary_lines(s, report["workers"])]
    lines += ["", "## Failures by category", ""] + category_table(s)
    failures = [(r, c) for r in report["cases"] for c in r["checks"] if not c["ok"]]
    if failures:
        lines += ["", "## Why cases failed", ""]
        lines += [f"- **{r['id']}** `{c['name']}`: {' '.join(c['reason'].split())}" for r, c in failures]
    if report.get("compare"):
        lines += ["", "## Before / after", ""] + compare_table(report["compare"])
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------- comparisons (modes side by side, before/after)

def mode_comparison(summaries: dict[str, dict]) -> list[str]:
    """Markdown table with one column per mode."""
    modes = list(summaries)
    rows = [
        ("Pass rate", lambda s: f"{s['passed']}/{s['cases']} ({s['pass_rate']:.0%})"),
        ("Mean latency s", lambda s: f"{s['mean_latency_ms'] / 1000:.1f}"),
        ("Median latency s", lambda s: f"{s.get('median_latency_ms', 0) / 1000:.1f}"),
        ("p95 latency s", lambda s: f"{s.get('p95_latency_ms', 0) / 1000:.1f}"),
        ("Mean cost $", lambda s: f"{s.get('mean_cost_usd', 0):.4f}"),
        ("Total cost $", lambda s: f"{s.get('total_cost_usd', 0):.4f}"),
        ("Mean tokens", lambda s: f"{s.get('mean_tokens', 0):.0f}"),
        ("Mean steps", lambda s: "—" if s.get("mean_steps") is None else f"{s['mean_steps']:.1f}"),
    ]
    lines = ["| Metric | " + " | ".join(modes) + " |", "|---|" + "---:|" * len(modes)]
    lines += [f"| {name} | " + " | ".join(fn(summaries[m]) for m in modes) + " |" for name, fn in rows]
    for cat in FAILURE_CATEGORIES:
        lines.append(f"| {cat} | " + " | ".join(str(len(summaries[m].get("failures_by_category", {}).get(cat, [])))
                                                for m in modes) + " |")
    return lines


def _with_cost(r: dict, model: str | None) -> dict:
    """A case result with cost_usd filled in from its tokens (results saved before costs were recorded)."""
    if r.get("cost_usd") is not None:
        return r
    from luna.trace import cost_usd, is_estimated
    if str(r.get("mode") or "").startswith("oracle") or str(model or "").startswith("none"):
        model = ORACLE_MODEL
    tokens = (r.get("input_tokens") or 0) + (r.get("output_tokens") or 0)
    return {**r, "cost_usd": cost_usd(model, r.get("input_tokens"), r.get("output_tokens")),
            "cost_estimated": is_estimated(model) and tokens > 0}


def compare_reports(old: dict, new: dict) -> dict:
    """Before/after numbers for two reports: pass rate, cost, latency and failures per category."""
    def side(report: dict) -> dict:
        cases = [_with_cost(r, report.get("model")) for r in report.get("cases") or []]
        s = summarize(cases, (report.get("summary") or {}).get("wall_ms", 0)) if cases else report.get("summary", {})
        return {"label": f"{report.get('stamp', '?')}-{report.get('mode', '?')}", "cases": s.get("cases", 0),
                "passed": s.get("passed", 0), "pass_rate": s.get("pass_rate", 0.0),
                "mean_cost_usd": s.get("mean_cost_usd", 0.0), "mean_latency_ms": s.get("mean_latency_ms", 0.0),
                "failures_by_category": s.get("failures_by_category", {})}
    return {"before": side(old), "after": side(new)}


def compare_table(cmp: dict) -> list[str]:
    b, a = cmp["before"], cmp["after"]
    lines = [f"Before `{b['label']}` · after `{a['label']}`", "",
             "| | Before | After | Change |", "|---|---:|---:|---:|",
             f"| Pass rate | {b['passed']}/{b['cases']} ({b['pass_rate']:.0%}) | {a['passed']}/{a['cases']}"
             f" ({a['pass_rate']:.0%}) | {(a['pass_rate'] - b['pass_rate']) * 100:+.0f} pts |",
             f"| Mean cost $ | {b['mean_cost_usd']:.4f} | {a['mean_cost_usd']:.4f} |"
             f" {a['mean_cost_usd'] - b['mean_cost_usd']:+.4f} |",
             f"| Mean latency s | {b['mean_latency_ms'] / 1000:.1f} | {a['mean_latency_ms'] / 1000:.1f} |"
             f" {(a['mean_latency_ms'] - b['mean_latency_ms']) / 1000:+.1f} |"]
    for cat in FAILURE_CATEGORIES:
        nb = len(b["failures_by_category"].get(cat, []))
        na = len(a["failures_by_category"].get(cat, []))
        ids = ", ".join(a["failures_by_category"].get(cat, []))
        lines.append(f"| {cat} | {nb} | {na}{f' ({ids})' if ids else ''} | {na - nb:+d} |")
    return lines


def write_report(report: dict, results_dir: Path) -> tuple[Path, Path]:
    results_dir.mkdir(parents=True, exist_ok=True)
    base = results_dir / f"{report['stamp']}-{report['mode']}"
    json_path, md_path = base.with_suffix(".json"), base.with_suffix(".md")
    json_path.write_text(json.dumps(report, indent=2, default=str) + "\n")
    md_path.write_text(to_markdown(report))
    return json_path, md_path


def _rel(p: Path) -> str:
    try:
        return str(Path(p).resolve().relative_to(ROOT))
    except ValueError:
        return str(p)


def _model_name(mode: str) -> str:
    if mode == "oracle":
        return "none (oracle: brute-force solver)"
    try:
        from luna.config import settings
        return settings().model
    except Exception:
        return "unknown"


# ---------------------------------------------------------------- CLI

def _modes(text: str) -> list[str]:
    modes = [m.strip() for m in text.split(",") if m.strip()]
    bad = [m for m in modes if m not in MODES]
    if not modes or bad:
        raise argparse.ArgumentTypeError(f"invalid mode {', '.join(bad) or text!r}; choose from {', '.join(MODES)}"
                                         " (comma-separate several)")
    return list(dict.fromkeys(modes))


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Run Luna's eval cases and check each one with code.")
    p.add_argument("--mode", type=_modes, default=["graph"],
                   help="agent loop to test, or 'oracle' (no LLM) to test the harness; comma-separate several "
                        "(e.g. graph,raw) to compare modes")
    p.add_argument("--cases", default="", help="comma-separated case ids, e.g. E01,E03 (default: all)")
    p.add_argument("--cases-file", type=Path, default=DEFAULT_CASES_FILE, help="path to the cases JSON")
    p.add_argument("--workers", type=int, default=3, help="cases run in parallel (default 3)")
    p.add_argument("--max-steps", type=int, default=None, help="agent step budget (default: LUNA_MAX_STEPS)")
    p.add_argument("--results-dir", type=Path, default=DEFAULT_RESULTS_DIR, help="where results files go")
    p.add_argument("--compare", type=Path, default=None, metavar="OLD.json",
                   help="an earlier results .json: print pass rate and failures per category before/after")
    p.add_argument("--against", type=Path, default=None, metavar="NEW.json",
                   help="with --compare: compare OLD against this saved results file instead of running cases")
    return p.parse_args(argv)


def _load_report(path: Path) -> dict:
    return json.loads(Path(path).read_text())


def _print_summary(s: dict, workers: int | None = None) -> None:
    for line in summary_lines(s, workers):
        print(line)
    print("Failures by category:")
    for line in category_table(s):
        print("  " + line)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.against and not args.compare:
        print("error: --against needs --compare OLD.json", file=sys.stderr)
        return 2
    old = None
    if args.compare:
        try:
            old = _load_report(args.compare)
            new = _load_report(args.against) if args.against else None
        except (OSError, ValueError) as ex:
            print(f"error: cannot read results file: {ex}", file=sys.stderr)
            return 2
        if new is not None:  # offline before/after of two saved runs
            for line in compare_table(compare_reports(old, new)):
                print(line)
            return 0

    only = [c.strip() for c in args.cases.split(",") if c.strip()]
    try:
        cases = load_cases(args.cases_file, only)
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as ex:
        print(f"error: cannot load cases from {args.cases_file}: {ex}", file=sys.stderr)
        return 2
    if not cases:
        print("No cases to run.", file=sys.stderr)
        return 2

    started = datetime.now()
    stamp = started.strftime("%Y%m%d-%H%M%S")
    summaries: dict[str, dict] = {}
    all_passed = True
    for mode in args.mode:
        print(f"Luna evals · mode {mode} · {len(cases)} case(s) · {args.workers} worker(s)", flush=True)
        t0 = time.perf_counter()
        results = run_all(cases, mode, args.workers, args.max_steps)
        report = {
            "mode": mode, "started": started.isoformat(timespec="seconds"), "stamp": stamp,
            "cases_file": _rel(args.cases_file), "model": _model_name(mode), "workers": args.workers,
            "max_steps": args.max_steps, "summary": summarize(results, int((time.perf_counter() - t0) * 1000)),
            "cases": results,
        }
        if old is not None:
            report["compare"] = compare_reports(old, report)
        json_path, md_path = write_report(report, args.results_dir)

        s = summaries[mode] = report["summary"]
        all_passed = all_passed and s["failed"] == 0
        for r in results:
            for c in r["checks"]:
                if not c["ok"]:
                    print(f"  ✗ {r['id']} [{r.get('failure_category')}] {c['name']}: {' '.join(c['reason'].split())[:300]}")
        _print_summary(s, args.workers)
        if old is not None:
            print("Before / after:")
            for line in compare_table(report["compare"]):
                print("  " + line)
        print(f"Results: {_rel(json_path)} and {_rel(md_path)}")

    if len(summaries) > 1:
        table = mode_comparison(summaries)
        print("Mode comparison:")
        for line in table:
            print("  " + line)
        base = args.results_dir / f"{stamp}-compare-{'-'.join(summaries)}"
        base.with_suffix(".md").write_text(f"# Luna evals: mode comparison, {started.isoformat(timespec='seconds')}\n\n"
                                           + "\n".join(table) + "\n")
        base.with_suffix(".json").write_text(json.dumps({"stamp": stamp, "modes": summaries}, indent=2) + "\n")
        print(f"Comparison: {_rel(base.with_suffix('.md'))}")
    return 0 if all_passed else 1


if __name__ == "__main__":
    sys.exit(main())
