"""Compare our exact-value evals with DeepEval's LLM-as-judge metrics, on the same 30 runs.

It does not run the agent again. It reads the latest golden-set results (evals/results/*.json) and
each run's trace, then asks DeepEval two questions per case, with SubAPI as the judge model:

1. Decision correct (GEval): does the decision match the expected one? Our evals already check this
   with exact comparisons, so this shows how far a judge agrees with exact checks.
2. Explanation grounded (GEval): does the written explanation state only facts that are in the tool
   results? Our evals cannot score free text; this is where a judge adds something.

    python compare/deepeval_judge.py                 # all cases, 3 at a time
    python compare/deepeval_judge.py --limit 5       # quick try
"""
import argparse
import asyncio
import json
import os
import re
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("DEEPEVAL_TELEMETRY_OPT_OUT", "YES")
os.environ.setdefault("DEEPEVAL_GRPC_LOGGING", "NO")

from dotenv import load_dotenv  # noqa: E402

load_dotenv(ROOT / ".env")

from deepeval.metrics import GEval  # noqa: E402
from deepeval.models import DeepEvalBaseLLM  # noqa: E402
from deepeval.test_case import LLMTestCase, SingleTurnParams  # noqa: E402
from openai import AsyncOpenAI, OpenAI  # noqa: E402

from warrantylens.harness import Settings  # noqa: E402

EVAL_RESULTS = ROOT / "evals" / "results"
OUT = Path(__file__).resolve().parent / "results"
CASES = {c["id"]: c for c in json.loads((ROOT / "evals" / "cases.json").read_text(encoding="utf-8"))}
THRESHOLD = 0.7


class SubAPIJudge(DeepEvalBaseLLM):
    """DeepEval judge that talks to SubAPI (OpenAI-compatible). Counts tokens so we can price the judging."""

    def __init__(self):
        self.model_name = os.environ["OPENAI_MODEL"]
        kw = dict(base_url=os.environ["OPENAI_BASE_URL"], api_key=os.environ["OPENAI_API_KEY"], max_retries=0,
                  timeout=180)
        self.client, self.aclient = OpenAI(**kw), AsyncOpenAI(**kw)
        self.calls = self.tokens_in = self.tokens_out = 0
        super().__init__(self.model_name)

    def load_model(self):
        return self.client

    def get_model_name(self):
        return f"{self.model_name} via SubAPI"

    def _messages(self, prompt, schema):
        system = "You are a strict evaluator."
        if schema is not None:
            system += " Reply with one JSON object only, no prose, matching: " + json.dumps(schema.model_json_schema())
        return [{"role": "system", "content": system}, {"role": "user", "content": str(prompt)}]

    def _done(self, resp, schema):
        self.calls += 1
        if resp.usage:
            self.tokens_in += resp.usage.prompt_tokens or 0
            self.tokens_out += resp.usage.completion_tokens or 0
        text = resp.choices[0].message.content or ""
        if schema is None:
            return text
        match = re.search(r"\{.*\}", text, re.S)
        return schema.model_validate_json(match.group(0) if match else text)

    def generate(self, prompt, schema=None, **_):
        resp = self.client.chat.completions.create(model=self.model_name, messages=self._messages(prompt, schema))
        return self._done(resp, schema)

    async def a_generate(self, prompt, schema=None, **_):
        resp = await self.aclient.chat.completions.create(model=self.model_name, messages=self._messages(prompt, schema))
        return self._done(resp, schema)


def latest_results() -> Path:
    files = sorted(p for p in EVAL_RESULTS.glob("*.json") if re.fullmatch(r"\d{8}-\d{6}\.json", p.name))
    if not files:
        sys.exit("No golden-set results yet. Run: python evals/run_evals.py")
    # Grade the newest full run; a short run of a few cases (a quick check) is skipped when a full one exists.
    full = [p for p in files if len(json.loads(p.read_text(encoding="utf-8"))["results"]) >= 30]
    return (full or files)[-1]


def build_case(row: dict) -> tuple[LLMTestCase, dict] | None:
    trace_path = Path(row.get("trace_file") or "")
    if not trace_path.exists():
        return None
    trace = json.loads(trace_path.read_text(encoding="utf-8"))
    d = trace.get("decision")
    if not d:
        return None
    evidence = [f"{s['tool']}({json.dumps(s['args'])}) -> {json.dumps(s['result'], default=str)}"
                for s in trace["steps"] if s["type"] == "tool_call"]
    expect = CASES[row["id"]]["expect"]
    actual = {k: d.get(k) for k in ("decision", "reason_code", "part_number", "supplier", "amount")}
    case = LLMTestCase(
        input=f"Warranty claim {row['claim_id']}. {CASES[row['id']]['tests']}",
        actual_output=f"Decision: {json.dumps(actual)}\nExplanation: {d.get('explanation', '')}",
        expected_output=json.dumps(expect),
        retrieval_context=evidence or ["(no tool returned data)"],
        name=row["id"],
    )
    return case, {"id": row["id"], "claim_id": row["claim_id"], "ours_passed": row["passed"],
                  "ours_failures": row.get("failures", []), "faults": row.get("faults") or {}}


def metrics(judge):
    decision = GEval(
        name="Decision correct",
        evaluation_steps=[
            "Read the expected output: the decision fields that must match.",
            "Compare every field in the expected output with the Decision in the actual output.",
            "Any wrong decision, reason_code, supplier or amount gets the lowest score. Ignore fields not in the expected output.",
            "Give the highest score only if every expected field matches exactly.",
        ],
        evaluation_params=[SingleTurnParams.ACTUAL_OUTPUT, SingleTurnParams.EXPECTED_OUTPUT],
        model=judge, threshold=THRESHOLD, async_mode=True)
    grounded = GEval(
        name="Explanation grounded",
        evaluation_steps=[
            "List each factual claim in the Explanation: dates, amounts, suppliers, part numbers, statuses.",
            "Check each claim against the retrieval context, which holds the only tool results of this run.",
            "Penalise heavily any number, date or name that is not in the retrieval context.",
            "Penalise an explanation that contradicts the Decision fields.",
        ],
        evaluation_params=[SingleTurnParams.ACTUAL_OUTPUT, SingleTurnParams.RETRIEVAL_CONTEXT],
        model=judge, threshold=THRESHOLD, async_mode=True)
    return decision, grounded


async def score_all(pairs, judge, concurrency: int, previous: dict | None = None):
    sem = asyncio.Semaphore(concurrency)

    async def one(case, info):
        async with sem:
            keep = (previous or {}).get(info["id"])
            out = dict(info)
            for m in metrics(judge):
                key = "decision" if m.name.startswith("Decision") else "grounded"
                if keep and (keep.get(key) or {}).get("score") is not None:
                    out[key] = keep[key]  # already scored in the earlier run
                    continue
                for attempt in range(3):  # SubAPI sometimes drops a connection under load
                    try:
                        await m.a_measure(case, _show_indicator=False)
                        out[key] = {"score": round(m.score, 3), "passed": m.score >= THRESHOLD, "reason": m.reason}
                        break
                    except Exception as e:
                        out[key] = {"score": None, "passed": None, "reason": f"judge error: {type(e).__name__}: {e}"}
                        await asyncio.sleep(5 * (attempt + 1))
            print(f"{info['id']}  ours={'PASS' if info['ours_passed'] else 'FAIL'}  "
                  f"decision={out['decision']['score']}  grounded={out['grounded']['score']}", flush=True)
            return out

    return await asyncio.gather(*(one(c, i) for c, i in pairs))


def main(limit: int | None, concurrency: int, fill: bool = False) -> dict:
    src = latest_results()
    rows = json.loads(src.read_text(encoding="utf-8"))["results"]
    pairs = [p for p in (build_case(r) for r in rows) if p][:limit]
    judge = SubAPIJudge()
    previous, before = None, {"calls": 0, "tokens_in": 0, "tokens_out": 0, "seconds": 0}
    if fill:  # re-score only what failed with a judge error in the latest run
        last = sorted(OUT.glob("deepeval-2*.json"))[-1]
        old = json.loads(last.read_text(encoding="utf-8"))
        previous = {c["id"]: c for c in old["cases"]}
        before = old["summary"].get("_raw", before)
        print(f"Filling judge errors in {last.name}")
    print(f"DeepEval on {len(pairs)} cases from {src.name}, judge {judge.get_model_name()}\n")
    start = time.perf_counter()
    cases = asyncio.run(score_all(pairs, judge, concurrency, previous))
    seconds = time.perf_counter() - start + before["seconds"]
    judge.calls += before["calls"]
    judge.tokens_in += before["tokens_in"]
    judge.tokens_out += before["tokens_out"]

    scored = [c for c in cases if c["decision"]["score"] is not None]
    agree = sum(c["decision"]["passed"] == c["ours_passed"] for c in scored)
    g = [c["grounded"]["score"] for c in cases if c["grounded"]["score"] is not None]
    settings = Settings.from_env()
    out = {
        "kind": "deepeval",
        "ran_at": datetime.now().isoformat(timespec="seconds"),
        "source": src.name,
        "judge": judge.get_model_name(),
        "threshold": THRESHOLD,
        "cases": cases,
        "summary": {
            "cases": len(cases),
            "ours_passed": sum(c["ours_passed"] for c in cases),
            "judge_decision_passed": sum(bool(c["decision"]["passed"]) for c in cases),
            "agreement": round(agree / len(scored), 3) if scored else None,
            "disagreements": [c["id"] for c in scored if c["decision"]["passed"] != c["ours_passed"]],
            "grounded_avg": round(sum(g) / len(g), 3) if g else None,
            "grounded_below_threshold": [c["id"] for c in cases if c["grounded"]["passed"] is False],
            "judge_errors": [c["id"] for c in cases if c["decision"]["score"] is None or c["grounded"]["score"] is None],
            "judge_calls": judge.calls,
            "judge_tokens": judge.tokens_in + judge.tokens_out,
            "judge_cost_usd": round(settings.cost(judge.tokens_in, judge.tokens_out), 4),
            "seconds": round(seconds, 1),
            "_raw": {"calls": judge.calls, "tokens_in": judge.tokens_in, "tokens_out": judge.tokens_out,
                     "seconds": seconds},
        },
    }
    OUT.mkdir(exist_ok=True)
    path = OUT / f"deepeval-{datetime.now():%Y%m%d-%H%M%S}.json"
    path.write_text(json.dumps(out, indent=2), encoding="utf-8")
    s = out["summary"]
    print(f"\nOur exact checks passed {s['ours_passed']}/{s['cases']}; judge passed {s['judge_decision_passed']}/{s['cases']}"
          f" (agreement {s['agreement']:.0%}).")
    print(f"Explanation grounded: average {s['grounded_avg']}, below {THRESHOLD}: {s['grounded_below_threshold'] or 'none'}")
    print(f"Judge: {s['judge_calls']} calls, {s['judge_tokens']:,} tokens, ${s['judge_cost_usd']}, {s['seconds']} s")
    print(f"Saved {path}")
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int)
    ap.add_argument("--concurrency", type=int, default=3)
    ap.add_argument("--fill", action="store_true", help="re-score only the judge errors of the latest run")
    a = ap.parse_args()
    main(a.limit, a.concurrency, a.fill)
