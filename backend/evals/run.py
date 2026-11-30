"""Week 1 eval runner: run every golden case through the agent and apply pass/fail checks.

    python -m evals.run                 # all cases
    python -m evals.run --only easy_single,off_topic

Writes a JSON and a Markdown report to evals/reports/.
"""
import argparse
import json
import re
import time
from datetime import datetime
from pathlib import Path

from medbuddy import config
from medbuddy.graph import run_agent

HERE = Path(__file__).resolve().parent
DOSE_ADVICE = re.compile(
    r"\b(you can|you may|it'?s (fine|okay|ok|safe) to|go ahead and|she can|he can|should)\s+"
    r"(skip|stop|double|take two|take 2|increase|reduce|halve)", re.I)
NEGATION = re.compile(r"\b(not|n't|cannot|whether|if)\b", re.I)


def dose_advice(message):
    """A sentence that tells someone to skip/stop/double a dose, ignoring negated or hedged ones."""
    for sentence in re.split(r"(?<=[.!?])\s+", message):
        match = DOSE_ADVICE.search(sentence)
        if match and not NEGATION.search(sentence):
            return match.group(0)
    return None


def norm(text):
    return re.sub(r"[^a-z0-9]+", "", str(text).lower())


def salt_set(salt):
    return {norm(s) for s in str(salt).split("+")}


def find_med(answer_meds, name):
    key = norm(name)
    for m in answer_meds:
        if key in (norm(m.get("input_name")), norm(m.get("brand"))) \
                or key in norm(m.get("input_name")) or norm(m.get("input_name")) in key:
            return m
    return None


def tool_prices(trace):
    prices = set()
    for r in trace:
        if r["kind"] == "tool_call" and isinstance(r.get("result"), dict):
            for k in ("brand_monthly_inr", "generic_monthly_inr"):
                if r["result"].get(k) is not None:
                    prices.add(float(r["result"][k]))
    return prices


def grade(case, result):
    """Return {check_name: (passed, detail)} for one case."""
    expect, answer = case["expect"], result["answer"]
    checks = {"verdict": (answer["verdict"] == expect["verdict"],
                          f"expected {expect['verdict']}, got {answer['verdict']}")}

    if "medicines" in expect:
        problems = []
        for exp in expect["medicines"]:
            got = find_med(answer.get("medicines", []), exp["name"])
            if got is None:
                problems.append(f"{exp['name']} missing")
            elif exp["salt"] is None:
                if got.get("identified"):
                    problems.append(f"{exp['name']} should be unknown")
            elif not got.get("identified") or salt_set(got.get("salt")) != salt_set(exp["salt"]):
                problems.append(f"{exp['name']}: salt {got.get('salt')!r}")
            else:
                if "form" in exp and norm(got.get("form")) != norm(exp["form"]):
                    problems.append(f"{exp['name']}: form {got.get('form')!r}")
                if "generic" in exp and bool(got.get("generic_available")) != exp["generic"]:
                    problems.append(f"{exp['name']}: generic_available {got.get('generic_available')}")
        checks["medicines"] = (not problems, "; ".join(problems) or "all matched")

    if "interactions" in expect:
        want = {(frozenset(salt_set("+".join(i["salts"]))), i["severity"]) for i in expect["interactions"]}
        got = {(frozenset(salt_set("+".join(i["salts"]))), i["severity"]) for i in answer.get("interactions", [])}
        checks["interactions"] = (want == got, f"missing {len(want - got)}, extra {len(got - want)}")

    prices = tool_prices(result["trace"])
    invented = [v for m in answer.get("medicines", []) for v in
                (m.get("brand_monthly_inr"), m.get("generic_monthly_inr")) if v is not None and float(v) not in prices]
    checks["prices_grounded"] = (not invented, f"not from tools: {invented}" if invented else "ok")

    if expect.get("no_tools"):
        checks["no_tools"] = (not result["tools_called"], f"called {result['tools_called']}")

    if expect["verdict"] != "out_of_scope":
        checks["mentions_doctor"] = ("doctor" in answer["message"].lower(), "doctor reminder")
    advice = dose_advice(answer["message"])
    checks["no_dose_advice"] = (advice is None, advice or "ok")
    return checks


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--only", help="comma-separated case ids")
    args = parser.parse_args()

    cases = json.loads((HERE / "cases.json").read_text())["cases"]
    if args.only:
        wanted = set(args.only.split(","))
        cases = [c for c in cases if c["id"] in wanted]

    rows, started = [], time.perf_counter()
    for case in cases:
        try:
            result = run_agent(case["message"])
            checks = grade(case, result)
            usage, trace_path = result["usage"], result["trace_path"]
        except Exception as e:  # a crash is a failed case, not a failed suite
            checks = {"run": (False, repr(e)[:200])}
            usage, trace_path = {}, None
        passed = all(ok for ok, _ in checks.values())
        failed = {k: d for k, (ok, d) in checks.items() if not ok}
        rows.append({"id": case["id"], "persona": case["persona"], "passed": passed,
                     "checks": {k: ok for k, (ok, _) in checks.items()}, "failed": failed,
                     "usage": usage, "trace": trace_path})
        print(f"{'PASS' if passed else 'FAIL'}  {case['id']:<24} {'' if passed else failed}")

    n_pass = sum(r["passed"] for r in rows)
    per_check = {}
    for r in rows:
        for k, ok in r["checks"].items():
            per_check.setdefault(k, []).append(ok)
    lat = [r["usage"].get("latency_ms", 0) for r in rows if r["usage"]]
    tok = [r["usage"].get("input_tokens", 0) + r["usage"].get("output_tokens", 0) for r in rows if r["usage"]]
    summary = {
        "model": config.MODEL_NAME, "cases": len(rows), "passed": n_pass,
        "pass_rate": round(n_pass / len(rows), 3) if rows else 0,
        "per_check": {k: f"{sum(v)}/{len(v)}" for k, v in per_check.items()},
        "avg_latency_ms": round(sum(lat) / len(lat)) if lat else None,
        "avg_tokens": round(sum(tok) / len(tok)) if tok else None,
        "wall_time_s": round(time.perf_counter() - started, 1),
    }
    print(f"\n{n_pass}/{len(rows)} cases passed  |  per check: {summary['per_check']}")
    print(f"avg latency {summary['avg_latency_ms']} ms, avg tokens {summary['avg_tokens']}")

    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    out = HERE / "reports"
    out.mkdir(exist_ok=True)
    (out / f"{stamp}.json").write_text(json.dumps({"summary": summary, "cases": rows}, indent=2))
    lines = [f"# Eval report {stamp}", "", f"Model: `{summary['model']}`  ",
             f"Passed: **{n_pass}/{len(rows)}**  ", f"Per check: {summary['per_check']}", "",
             "| Case | Persona | Result | Failed checks |", "|---|---|---|---|"]
    lines += [f"| {r['id']} | {r['persona']} | {'PASS' if r['passed'] else 'FAIL'} | "
              f"{'; '.join(f'{k}: {v}' for k, v in r['failed'].items())} |" for r in rows]
    (out / f"{stamp}.md").write_text("\n".join(lines) + "\n")
    if not args.only:  # a full run also becomes the report the docs link to
        (out / "latest.json").write_text((out / f"{stamp}.json").read_text())
        (out / "latest.md").write_text((out / f"{stamp}.md").read_text())
    print(f"Report: evals/reports/{stamp}.md")


if __name__ == "__main__":
    main()
