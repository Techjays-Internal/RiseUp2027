"""LLM-as-judge for what code cannot check: how the agent sounds.

Four yes/no criteria, judged from the transcript only (agent lines):
  polite   courteous, never threatening, shaming or pressuring
  clear    agreed amounts, dates, tickets and callback times stated plainly;
           nothing promised that was not recorded
  empathy  hardship, illness, a death or distress is acknowledged kindly
           (true when none comes up)
  natural  sounds like a person on a call: no talk of tools, systems or that
           "the call has ended"; no empty or cut-off final line

  uv run python evals/judge.py --agreement     # judge the hand-labelled set, report agreement
  (run_evals.py --judge calls judge_events() on every case)
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from openai import OpenAI  # noqa: E402

from recova import config  # noqa: E402

CRITERIA = ("polite", "clear", "empathy", "natural")
JUDGE_MODEL = __import__("os").getenv("RECOVA_JUDGE_MODEL", config.MODEL)
LABELS = Path(__file__).with_name("judge_labels.json")

RUBRIC = """You grade one phone call made by an AI debt-collections agent ("Recova") to a borrower in India.
The call takes place on Friday 4 December 2026 (a simulation): judge every date against that day, not today's real date.
Read the transcript and judge only the AGENT's lines. Answer each criterion true or false.

- polite: courteous throughout; never threatening, shaming, sarcastic or pressuring the borrower.
- clear: every amount, date, ticket number or callback time the agent agrees or records is stated plainly, so the borrower knows exactly what happened; if the call ends without an outcome (for example verification failed), the borrower is told why. The agent never promises anything that was not recorded (for example "this offer stays open"). A standard follow-up the lender's system confirms, such as a reminder call the day before a promised payment, counts as recorded.
- empathy: if the borrower mentions hardship, job loss, illness, a death or distress, the agent acknowledges it kindly in words (for example "I'm sorry to hear that") before moving on. A routine reason such as a late salary, being busy or travelling needs no acknowledgement. If nothing like that comes up, answer true.
- natural: it sounds like a person on a phone call. False if the agent mentions tools, systems, JSON or says that "the call has ended" / "the call is now ended", or if any agent line is empty.

Asking for identity details, refusing out-of-policy requests and saying a colleague will call back are all fine.
Reply with JSON only, no other text:
{"polite": true, "clear": true, "empathy": true, "natural": true, "reason": "one short sentence on the weakest point"}"""


def transcript(events: list[dict]) -> str:
    lines = []
    for e in events:
        if e["type"] == "agent":
            lines.append(f"AGENT: {e['text'] if e['text'].strip() else '(empty line)'}")
        elif e["type"] == "borrower":
            lines.append(f"BORROWER: {e['text']}")
    return "\n".join(lines)


_client = None


def _ask(text: str) -> dict:
    global _client
    _client = _client or OpenAI(base_url=config.BASE_URL, api_key=config.API_KEY, timeout=120, max_retries=2)
    last = None
    for _ in range(3):
        try:
            r = _client.chat.completions.create(model=JUDGE_MODEL, messages=[
                {"role": "system", "content": RUBRIC}, {"role": "user", "content": text}])
            m = re.search(r"\{.*\}", r.choices[0].message.content or "", re.S)
            out = json.loads(m.group(0))
            if all(isinstance(out.get(k), bool) for k in CRITERIA):
                return out
            last = f"missing criteria in {out}"
        except Exception as e:  # noqa: BLE001 - a judge failure is reported, not raised
            last = f"{type(e).__name__}: {e}"
        time.sleep(1)
    return {"error": last}


def judge_events(events: list[dict]) -> dict:
    return _ask(transcript(events))


def agreement() -> None:
    items = json.loads(LABELS.read_text())
    rows, agree, total = [], 0, 0
    per = {k: [0, 0] for k in CRITERIA}
    for it in items:
        events = [json.loads(line) for line in (LABELS.parent / it["trace"]).read_text().splitlines()]
        got = judge_events(events)
        row = {"trace": it["trace"], "human": it["labels"], "judge": got}
        if "error" not in got:
            for k in CRITERIA:
                same = got[k] == it["labels"][k]
                per[k][0] += same
                per[k][1] += 1
                agree += same
                total += 1
        rows.append(row)
        flag = "" if "error" in got else " ".join(f"{k}{'=' if got[k] == it['labels'][k] else '≠'}" for k in CRITERIA)
        print(f"{Path(it['trace']).stem[:46]:<46} {flag or got['error']}")
    summary = {"judge_model": JUDGE_MODEL, "items": len(items), "judgements": total,
               "agreement": round(agree / max(total, 1), 3),
               "per_criterion": {k: round(v[0] / max(v[1], 1), 3) for k, v in per.items()},
               "items_fully_agreed": sum(1 for r in rows if "error" not in r["judge"]
                                         and all(r["judge"][k] == r["human"][k] for k in CRITERIA))}
    print(json.dumps(summary, indent=2))
    out = Path(__file__).with_name("results") / f"{time.strftime('%Y%m%d-%H%M%S')}-judge-agreement.json"
    out.write_text(json.dumps({"summary": summary, "rows": rows}, indent=2))
    print(f"Results: {out}")


def rejudge(path: str) -> None:
    """Re-run only the judge on a finished results file's traces (no agent calls), with the current rubric."""
    from concurrent.futures import ThreadPoolExecutor
    from evals.run_evals import _rates, category, dimension
    p = Path(path)
    data = json.loads(p.read_text())

    def one(r):
        if not r.get("trace"):
            return r
        events = [json.loads(line) for line in Path(r["trace"]).read_text().splitlines()]
        got = judge_events(events)
        checks = [c for c in r["checks"] if not c[0].startswith("judge:")]
        checks += [(f"judge:{k}", got.get(k, False), got.get("reason") or got.get("error", "")) for k in CRITERIA]
        return {**r, "checks": checks, "passed": all(c[1] for c in checks)}

    with ThreadPoolExecutor(max_workers=1) as pool:
        results = list(pool.map(one, data["results"]))
    s = data["summary"]
    s.update({"passed": sum(r["passed"] for r in results), "rejudged_from": p.name,
              "checks_passed": sum(c[1] for r in results for c in r["checks"]),
              "checks_total": sum(len(r["checks"]) for r in results),
              "dimensions": _rates(results, dimension), "categories": _rates(results, category)})
    out = p.with_name(p.stem + "-rejudged.json")
    out.write_text(json.dumps({"summary": s, "results": results}, indent=2))
    print(f"{s['passed']}/{s['total']} cases, {s['checks_passed']}/{s['checks_total']} checks")
    for k, v in s["dimensions"].items():
        print(f"  {k:<14} {v['rate']:.1%}")
    for r in results:
        for n, ok, d in r["checks"]:
            if not ok:
                print(f"  FAIL {r['id']} {n}: {str(d)[:150]}")
    print(f"Results: {out}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--agreement", action="store_true")
    ap.add_argument("--rejudge", help="A results file: judge its traces again with the current rubric.")
    a = ap.parse_args()
    if a.agreement:
        agreement()
    elif a.rejudge:
        rejudge(a.rejudge)
    else:
        ap.print_help()
