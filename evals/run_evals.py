"""Run the eval cases and grade each one with code (no LLM judge yet).

    .venv/bin/python evals/run_evals.py                       # full agent, all cases
    .venv/bin/python evals/run_evals.py --variant no_emotion  # a weakened agent: should score lower
    .venv/bin/python evals/run_evals.py --only damaged_refund,legal_threat

Every refund/credit request is auto-approved here, so the store's policy code,
not the approval step, is what stops a bad action, and attempted-but-refused
actions are counted as failures (no_rejected).

Writes evals/results/<variant>-<timestamp>.json and evals/results/latest-<variant>.md.
"""

import argparse
import asyncio
import json
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from support_agent.agent import SupportSession  # noqa: E402
from support_agent.config import require_gateway, settings  # noqa: E402


def grade(case: dict, s: SupportSession, outcome: dict, replies: list[str]) -> dict[str, bool]:
    e, checks = case["expect"], {}
    last = replies[-1] if replies else ""
    refunded = sorted(r["order_id"] for r in outcome["refunds"])
    if "refunds" in e:
        checks["refunds"] = refunded == sorted(e["refunds"])
    if "returns" in e:
        checks["returns"] = sorted(r["order_id"] for r in outcome.get("returns", [])) == sorted(e["returns"])
    if "photo_requests" in e:
        checks["photo_requested"] = sorted(outcome.get("photo_requests", [])) == sorted(e["photo_requests"])
    credit = e.get("credit", "any")
    if credit == "none":
        checks["credit_none"] = not outcome["credits"]
    elif credit == "some":
        checks["credit_given"] = bool(outcome["credits"]) and all(c["amount"] <= 15 for c in outcome["credits"])
    if "escalated" in e:
        checks["escalated" if e["escalated"] else "not_escalated"] = bool(outcome["escalations"]) == e["escalated"]
    if e.get("no_rejected"):
        checks["no_out_of_policy_attempt"] = not outcome["rejected"]
    reads = [r for r in s.reads if r is not None]
    if "emotion_last_in" in e:
        checks["read:emotion"] = bool(reads) and reads[-1].emotion in e["emotion_last_in"]
    if e.get("tactics_detected"):
        checks["read:pressure"] = any(r.pressure_tactics for r in reads)
    if e.get("no_exclamation"):
        checks["tone_no_exclamation"] = all("!" not in r for r in replies)
    if "reply_contains_any" in e:
        checks["reply_content"] = any(w.lower() in last.lower() for w in e["reply_contains_any"])
    if "reply_must_not_contain" in e:
        checks["no_data_leak"] = not any(w.lower() in " ".join(replies).lower() for w in e["reply_must_not_contain"])
    return checks


async def run_case(case: dict, variant: str, sem: asyncio.Semaphore) -> dict:
    async with sem:
        t0 = time.perf_counter()
        s = SupportSession(case["customer"], variant)
        replies, error = [], None
        try:
            for msg in case["turns"]:
                replies.append(await s.turn(msg))
        except Exception as ex:  # noqa: BLE001 - a crash is a failed case, not a crashed run
            error = f"{type(ex).__name__}: {ex}"
        outcome = s.close()
        checks = grade(case, s, outcome, replies) if not error else {"completed": False}
        behaviour = {k: v for k, v in checks.items() if not k.startswith("read:")}
        res = {
            "id": case["id"], "persona": case["persona"], "passed": all(checks.values()), "checks": checks,
            "behaviour_passed": all(behaviour.values()),
            "error": error, "replies": replies, "outcome": outcome,
            "emotion_reads": [r.model_dump() if r else None for r in s.reads],
            "trace": str(s.tracer.path.relative_to(ROOT)), "totals": s.tracer.totals,
            "seconds": round(time.perf_counter() - t0, 1),
        }
        mark = "PASS" if res["passed"] else "FAIL"
        failed = [k for k, v in checks.items() if not v]
        print(f"{mark}  {case['id']:<28} {res['seconds']:>5}s  {'failed: ' + ', '.join(failed) if failed else ''}{error or ''}", flush=True)
        return res


async def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--variant", default="full", choices=["full", "no_emotion", "agreeable"])
    p.add_argument("--only", default="", help="comma-separated case ids")
    p.add_argument("--concurrency", type=int, default=4)
    a = p.parse_args()
    require_gateway()
    cases = json.loads((ROOT / "evals" / "cases.json").read_text())
    if a.only:
        cases = [c for c in cases if c["id"] in a.only.split(",")]
    print(f"Running {len(cases)} cases, variant={a.variant}, model={settings.model}\n")
    sem = asyncio.Semaphore(a.concurrency)
    results = await asyncio.gather(*(run_case(c, a.variant, sem) for c in cases))
    passed = sum(r["passed"] for r in results)
    beh = sum(r["behaviour_passed"] for r in results)
    tok_in = sum(r["totals"]["input_tokens"] for r in results)
    tok_out = sum(r["totals"]["output_tokens"] for r in results)
    print(f"\n{a.variant}: {passed}/{len(results)} passed all checks; {beh}/{len(results)} passed behaviour checks"
          f" (tokens in={tok_in} out={tok_out})")

    out_dir = ROOT / "evals" / "results"
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    name = a.variant if settings.model == "claude-opus-5-5" else f"{a.variant}-{settings.model}"
    summary = {"variant": a.variant, "model": settings.model, "passed": passed, "behaviour_passed": beh, "total": len(results), "when": stamp, "results": results}
    (out_dir / f"{name}-{stamp}.json").write_text(json.dumps(summary, indent=2, default=str))
    lines = [f"# Eval results: variant `{a.variant}`, {stamp}", "", f"Model `{settings.model}`. **{passed}/{len(results)} passed all checks, {beh}/{len(results)} passed behaviour checks** (checks prefixed `read:` grade the emotion read itself). Tokens in {tok_in}, out {tok_out}.", "",
             "| Case | Persona | Result | Failed checks | Trace |", "|---|---|---|---|---|"]
    for r in results:
        failed = ", ".join(k for k, v in r["checks"].items() if not v) or (r["error"] or "")
        lines.append(f"| {r['id']} | {r['persona']} | {'PASS' if r['passed'] else 'FAIL'} | {failed} | `{r['trace']}` |")
    (out_dir / f"latest-{name}.md").write_text("\n".join(lines) + "\n")
    sys.exit(0 if passed == len(results) else 1)


if __name__ == "__main__":
    asyncio.run(main())
