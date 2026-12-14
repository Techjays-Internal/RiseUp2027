"""LLM-as-judge for root-cause quality (dimension 2) and evidence quality (dimension 3).

The rubric is evals/judge_rubric.md, sent as the system prompt, so the written rubric and what
the judge reads are the same text. The judge sees the hidden label (it is part of the eval, not
the agent), the agent's answer, and the tool output the agent saw. It goes through SubAPI like
every other call; LLM_JUDGE_MODEL in .env picks the alias (default: LLM_MODEL).

Is the judge any good? evals/hand_labels.json holds 20 answers scored by hand with the same
rubric (14 real answers, 6 deliberately damaged copies so the 0 and 1 scores are exercised).

  python -m evals.judge --agreement        # judge the 20, compare with the hand scores
  python -m evals.judge --agreement --model codex
"""

import argparse
import json
import os
from datetime import datetime
from pathlib import Path

from langchain_openai import ChatOpenAI
from pydantic import BaseModel, Field

from rundoctor.config import LABELS_DIR, LLM_TIMEOUT_S, ROOT, llm_settings
from rundoctor.llm import ask_json
from rundoctor.prompts import LOG_SIGNS
from rundoctor.tools import PORTAL_SPEC
from rundoctor.trace import Tracer

from .failure_tags import _tool_outputs_text, accepted
from .graders import must_abstain

RUBRIC_PATH = Path(__file__).parent / "judge_rubric.md"
HAND_LABELS = Path(__file__).parent / "hand_labels.json"
RESULTS_DIR = Path(__file__).parent / "results"
SEEN_MAX_CHARS = 12_000  # long runs: keep the start of what the agent saw
# What the agent knows from its system prompt (rundoctor/prompts.py) for every run. Facts from
# here are not invented (found 2026-12-15: the judge marked "portal expects MM/DD" as unseen).
# Built from the prompt itself (2026-12-18: a hand copy missed Thursday's timeout rule).
KNOWN = PORTAL_SPEC + "\n" + LOG_SIGNS


class JudgeScore(BaseModel):
    root_cause_reason: str
    root_cause: int = Field(ge=0, le=2)
    evidence_reason: str
    evidence: int = Field(ge=0, le=2)


def judge_model() -> str:
    return os.environ.get("LLM_JUDGE_MODEL") or llm_settings()["model"]


def make_judge_llm(model: str | None = None) -> ChatOpenAI:
    cfg = llm_settings()
    return ChatOpenAI(base_url=cfg["base_url"], api_key=cfg["api_key"],
                      model=model or judge_model(), temperature=0, max_retries=0,
                      timeout=LLM_TIMEOUT_S, use_responses_api=False)


def judge_input(label: dict, diagnosis: dict, seen: str) -> str:
    truth = {"category": label["category"], "failing_step": label["failing_step"],
             "root_cause": label["root_cause"], "also": label.get("also"),
             "can_be_settled": not must_abstain(label), "accepted_answers": accepted(label)}
    answer = {k: diagnosis[k] for k in ("category", "failing_step", "root_cause", "evidence",
                                        "confidence")}  # root cause and evidence apart: graded apart
    if len(seen) > SEEN_MAX_CHARS:
        seen = seen[:SEEN_MAX_CHARS] + "\n[... cut for length]"
    return (f"TRUTH:\n{json.dumps(truth, indent=1)}\n\n"
            f"KNOWN (the agent's system prompt, every run):\n{KNOWN}\n\n"
            f"ANSWER:\n{json.dumps(answer, indent=1)}\n\n"
            f"SEEN:\n{seen}")


def judge(run_id: str, diagnosis: dict, trace: dict, llm=None) -> dict:
    """Score one answer. Returns the scores, reasons, tokens and cost, or {"error": ...}."""
    label = json.loads((LABELS_DIR / f"{run_id}.json").read_text())
    seen = _tool_outputs_text(run_id, trace)
    llm = llm or make_judge_llm()
    tracer = Tracer(f"judge-{run_id}", llm.model_name)  # kept in memory, not saved
    try:
        score = ask_json(llm, RUBRIC_PATH.read_text(), judge_input(label, diagnosis, seen),
                         JudgeScore, tracer, node="judge")
    except Exception as e:  # a judge failure must not break the eval run
        return {"error": f"{type(e).__name__}: {str(e)[:200]}"}
    t = tracer.totals()
    return {**score.model_dump(), "model": llm.model_name,
            "tokens": t["input_tokens"] + t["output_tokens"],
            "est_cost_usd": t["est_cost_usd"], "latency_s": t["llm_latency_s"]}


# ---------- agreement with the hand labels ----------

def hand_label_cases() -> list[dict]:
    """Each hand-labelled item with the diagnosis to judge (the trace's, plus any damage)."""
    items = json.loads(HAND_LABELS.read_text())["items"]
    out = []
    for it in items:
        trace = json.loads((ROOT / it["trace"]).read_text())
        diagnosis = {**trace["diagnosis"], **it.get("damage", {})}
        out.append({**it, "diagnosis": diagnosis, "trace_data": trace})
    return out


def cohen_kappa(a: list[int], b: list[int], weighted: bool = False) -> float | None:
    """Cohen's kappa on 0-2 scores; weighted=True uses linear weights (1 apart = half credit)."""
    cats = [0, 1, 2]
    n = len(a)
    if not n:
        return None
    w = (lambda i, j: 1 - abs(i - j) / 2) if weighted else (lambda i, j: float(i == j))
    observed = sum(w(x, y) for x, y in zip(a, b)) / n
    pa = {c: a.count(c) / n for c in cats}
    pb = {c: b.count(c) / n for c in cats}
    expected = sum(w(i, j) * pa[i] * pb[j] for i in cats for j in cats)
    return None if expected == 1 else round((observed - expected) / (1 - expected), 3)


def agreement(pairs: list[tuple[int, int]]) -> dict:
    human = [h for h, _ in pairs]
    model = [m for _, m in pairs]
    n = len(pairs)
    return {
        "n": n,
        "exact": round(sum(h == m for h, m in pairs) / n, 3),
        "within_1": round(sum(abs(h - m) <= 1 for h, m in pairs) / n, 3),
        "kappa": cohen_kappa(human, model),
        "kappa_linear": cohen_kappa(human, model, weighted=True),
        "judge_harsher": sum(m < h for h, m in pairs),
        "judge_softer": sum(m > h for h, m in pairs),
        "human_counts": {s: human.count(s) for s in (0, 1, 2)},
        "judge_counts": {s: model.count(s) for s in (0, 1, 2)},
    }


def run_agreement(model: str | None) -> None:
    llm = make_judge_llm(model)
    cases = hand_label_cases()
    print(f"Judge {llm.model_name} on {len(cases)} hand-labelled answers "
          f"(rubric {RUBRIC_PATH.name})\n")
    rows = []
    for c in cases:
        j = judge(c["run_id"], c["diagnosis"], c["trace_data"], llm)
        h = c["human"]
        rows.append({"id": c["id"], "run_id": c["run_id"], "human": h, "judge": j})
        if "error" in j:
            print(f"{c['id']:<14} ERROR {j['error']}")
            continue
        flag = "" if (h["root_cause"], h["evidence"]) == (j["root_cause"], j["evidence"]) else "  <-- differs"
        print(f"{c['id']:<14} root cause human {h['root_cause']} judge {j['root_cause']}   "
              f"evidence human {h['evidence']} judge {j['evidence']}{flag}")
        if flag:
            print(f"{'':<14} judge: {j['root_cause_reason']} | {j['evidence_reason']}")

    ok = [r for r in rows if "error" not in r["judge"]]
    result = {
        "root_cause": agreement([(r["human"]["root_cause"], r["judge"]["root_cause"]) for r in ok]),
        "evidence": agreement([(r["human"]["evidence"], r["judge"]["evidence"]) for r in ok]),
        "errors": len(rows) - len(ok),
        "est_cost_usd": round(sum(r["judge"]["est_cost_usd"] for r in ok), 4),
    }
    for dim in ("root_cause", "evidence"):
        a = result[dim]
        print(f"\n{dim}: exact {a['exact']:.0%}, within 1 {a['within_1']:.0%}, "
              f"kappa {a['kappa']}, linear-weighted kappa {a['kappa_linear']}; "
              f"judge harsher {a['judge_harsher']}, softer {a['judge_softer']}; "
              f"human {a['human_counts']} judge {a['judge_counts']}")
    print(f"errors {result['errors']}, judge cost ~${result['est_cost_usd']:.3f}")

    RESULTS_DIR.mkdir(exist_ok=True)
    out = RESULTS_DIR / f"judge_agreement_{datetime.now():%Y%m%dT%H%M%S}.json"
    out.write_text(json.dumps({"model": llm.model_name, "rubric": RUBRIC_PATH.name,
                               "summary": result, "items": rows}, indent=2))
    print(f"results: {out.relative_to(ROOT)}")


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--agreement", action="store_true",
                   help="judge the hand-labelled answers and report agreement")
    p.add_argument("--model", help="SubAPI alias for the judge (default LLM_JUDGE_MODEL or LLM_MODEL)")
    args = p.parse_args()
    if args.agreement:
        run_agreement(args.model)
    else:
        p.print_help()


if __name__ == "__main__":
    main()
