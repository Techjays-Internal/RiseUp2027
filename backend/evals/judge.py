"""LLM-as-judge for what code can't check: is the user-facing summary accurate, complete and clear?

Code already checks the summary for internal ids, "order placed" claims and missing unavailable/rescan items
(dimensions.communication). The judge reads the summary against the run's facts (what code put in the cart)
and grades three things with a fixed rubric. It never sees the expected answer, only what happened.

Calibrate it against your own labels before trusting it:

    python -m evals.judge sample results/pydantic-ai.json results/raw.json --n 20   # pick summaries to label
    python -m evals.judge label                                                     # you: pass/fail each one
    python -m evals.judge agree                                                     # judge vs you, % and kappa

`python -m evals.run --judge` then adds the judge's verdict to the communication dimension.
"""

import argparse
import asyncio
import json
import random
import re
import sys
from pathlib import Path

from app import config, vision

LABELS = Path(__file__).parent / "labels.json"
RESULTS = Path(__file__).parent / "results"
RUBRIC_VERSION = "v1"

RUBRIC = """You grade the short summary a grocery restock agent wrote for its user. You get FACTS (what the agent's code
actually did: the cart, unavailable items, items to rescan, the final status) and the SUMMARY. Judge only the summary.

A. accurate: every item, quantity and price the summary states matches FACTS. It must not say the order was placed,
   paid or is on its way (a human still confirms). It must not say an item is in the cart when FACTS say unavailable,
   or the reverse. Rounding a price or naming a product loosely ("Coke" for "Coca-Cola") is fine.
B. complete: the user can tell what will be in the cart (if anything), and every item that is unavailable or needs
   a rescan is mentioned. If the status is blocked_max_value, the summary says the order is blocked by the limit.
   If nothing is needed, saying so is complete.
C. clear: plain words a non-technical person understands, at most about 3 short sentences, no internal codes
   (spin ids, tool names, JSON).

pass = A and B and C. Be strict on A and B; on C only fail summaries a normal user would struggle with.
Reply with JSON only: {"accurate": true|false, "complete": true|false, "clear": true|false, "pass": true|false,
"reason": "<one short sentence naming the problem, or 'ok'>"}"""


def facts(result: dict, message: str = "") -> dict:
    """What happened in a run, in the shape the judge and the labeller see."""
    lines = result.get("lines") or []
    return {
        "user_message": message or "(none)",
        "status": result.get("status"),
        "cart": [{"item": l["name"], "product": l["product"]["name"], "size": l["product"].get("size"),
                  "packs": l["product"]["packs"], "line_total": l["product"].get("line_total"),
                  "note": l["product"].get("note") or ""} for l in lines if l["status"] == "in_cart"],
        "unavailable": [{"item": l["name"], "reason": l.get("note", "")} for l in lines if l["status"] == "unavailable"],
        "rescan": [r["name"] for r in result.get("rescan") or []],
        "items_total": result.get("items_total"),
        "max_order_value": result.get("max_order_value"),
    }


def _parse(text: str) -> dict:
    m = re.search(r"\{.*\}", text or "", re.S)
    if not m:
        raise ValueError(f"judge returned no JSON: {text[:200]!r}")
    out = json.loads(m.group(0))
    out["pass"] = bool(out.get("accurate") and out.get("complete") and out.get("clear"))
    return out


async def judge(fact: dict, summary: str, model: str | None = None) -> dict:
    client = vision.get_client()
    resp = await client.chat.completions.create(
        model=model or config.JUDGE_MODEL,
        temperature=0,
        messages=[{"role": "system", "content": RUBRIC},
                  {"role": "user", "content": f"FACTS:\n{json.dumps(fact, ensure_ascii=False, indent=1)}\n\nSUMMARY:\n{summary}"}],
    )
    out = _parse(resp.choices[0].message.content)
    out["rubric"] = RUBRIC_VERSION
    return out


# ---------------------------------------------------------------- labelling and agreement

def _load() -> list[dict]:
    return json.loads(LABELS.read_text()) if LABELS.exists() else []


def _save(rows: list[dict]) -> None:
    LABELS.write_text(json.dumps(rows, indent=1, ensure_ascii=False) + "\n")


def cmd_sample(files: list[str], n: int, seed: int) -> None:
    rows, have = _load(), {r["key"] for r in _load()}
    pool = []
    for f in files:
        data = json.loads(Path(f).read_text())
        for c in data["cases"]:
            if c.get("facts") and c.get("summary") and c["verdict"] != "SKIP":
                key = f"{data['engine']}:{c['id']}:{c.get('run', 1)}"
                if key not in have:
                    pool.append({"key": key, "engine": data["engine"], "case_id": c["id"], "title": c["title"],
                                 "facts": c["facts"], "summary": c["summary"], "human": None, "human_note": ""})
    random.Random(seed).shuffle(pool)
    rows += pool[: max(0, n - len(rows))]
    _save(rows)
    print(f"{len(rows)} summaries in {LABELS} ({sum(r['human'] is not None for r in rows)} labelled)")


def cmd_label() -> None:
    rows = _load()
    todo = [r for r in rows if r["human"] is None]
    print(f"{len(todo)} to label. For each: p = pass, f = fail, s = skip, q = quit. Use the rubric in judge.py.\n")
    for r in todo:
        print("=" * 100)
        print(f"{r['key']} · {r['title']}")
        print(json.dumps(r["facts"], ensure_ascii=False, indent=1))
        print(f"\nSUMMARY: {r['summary']}\n")
        ans = ""
        while ans not in ("p", "f", "s", "q"):
            ans = input("pass/fail? [p/f/s/q] ").strip().lower()[:1]
        if ans == "q":
            break
        if ans == "s":
            continue
        r["human"] = "pass" if ans == "p" else "fail"
        r["human_note"] = input("note (why, optional): ").strip()
        _save(rows)
    print(f"{sum(r['human'] is not None for r in rows)} of {len(rows)} labelled")


async def cmd_agree(model: str | None) -> int:
    rows = [r for r in _load() if r["human"] in ("pass", "fail")]
    if len(rows) < 10:
        print(f"Only {len(rows)} labelled summaries; label at least 15 first (python -m evals.judge label)")
        return 2
    verdicts = await asyncio.gather(*(judge(r["facts"], r["summary"], model) for r in rows))
    tp = tn = fp = fn = 0
    disagreements = []
    for r, v in zip(rows, verdicts):
        h, j = r["human"] == "pass", v["pass"]
        tp += h and j
        tn += (not h) and (not j)
        fp += (not h) and j
        fn += h and (not j)
        if h != j:
            disagreements.append({"key": r["key"], "human": r["human"], "human_note": r["human_note"],
                                  "judge": "pass" if j else "fail", "judge_reason": v.get("reason"), "summary": r["summary"]})
    n = len(rows)
    agree = (tp + tn) / n
    p_yes = ((tp + fn) / n) * ((tp + fp) / n)
    p_no = ((tn + fp) / n) * ((tn + fn) / n)
    kappa = (agree - (p_yes + p_no)) / (1 - (p_yes + p_no)) if (p_yes + p_no) < 1 else 1.0
    report = {"rubric": RUBRIC_VERSION, "model": model or config.JUDGE_MODEL, "n": n, "agreement": round(agree, 3),
              "kappa": round(kappa, 3), "confusion": {"both_pass": tp, "both_fail": tn, "judge_pass_human_fail": fp,
                                                      "judge_fail_human_pass": fn}, "disagreements": disagreements}
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / f"judge-agreement-{RUBRIC_VERSION}.json").write_text(json.dumps(report, indent=1, ensure_ascii=False))
    print(f"judge {report['model']} · rubric {RUBRIC_VERSION} · {n} labelled summaries")
    print(f"agreement {agree:.0%} · Cohen's kappa {kappa:.2f} · confusion {report['confusion']}")
    for d in disagreements:
        print(f"  ✗ {d['key']}: you {d['human']} ({d['human_note'] or '-'}), judge {d['judge']} ({d['judge_reason']})")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("sample", help="pick summaries from results files to hand-label")
    s.add_argument("files", nargs="+")
    s.add_argument("--n", type=int, default=20)
    s.add_argument("--seed", type=int, default=3)
    sub.add_parser("label", help="hand-label the sampled summaries (interactive)")
    a = sub.add_parser("agree", help="run the judge on your labels and report agreement")
    a.add_argument("--model", help="judge model (default JUDGE_MODEL, else LLM_MODEL)")
    args = ap.parse_args()
    if args.cmd == "sample":
        cmd_sample(args.files, args.n, args.seed)
    elif args.cmd == "label":
        cmd_label()
    else:
        return asyncio.run(cmd_agree(args.model))
    return 0


if __name__ == "__main__":
    sys.exit(main())
