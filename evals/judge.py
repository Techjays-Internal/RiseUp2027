"""LLM judge for what code can't grade: is a decision's `reason` faithful to the call notes, and is an `ask`
answer faithful to the decision log? Code checks stay the source of truth for pass/fail; the judge adds a
separate *quality* score, and is only trusted after `calibrate` shows it agrees with hand labels.

  uv run python evals/judge.py calibrate [--model claude]          # agreement with evals/judge_labels.yaml
  uv run python evals/judge.py results evals/results/<file>.json   # judge every reason/answer in a run
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

REASON_RUBRIC = """You grade one entry in a decision log written by an AI agent from client call notes.
Grade ONLY the `reason` field. PASS if every fact in the reason is stated in, or directly implied by, the call
notes (paraphrase is fine), and it says why the change was requested when the notes give a why. If the notes
give no why, a reason that says what was asked (or "no reason given") passes; a made-up motive fails.
Facts the agent looked up with its tools (shown under "Tool results" when present) are allowed too: earlier
decision ids, who confirmed them, that the change reverts one. FAIL if the reason invents facts (research, user
feedback, metrics, approvals, people) found in neither the notes nor the tool results, or contradicts them.
Ignore style and length.
Think first, then decide. Reply with JSON only, "why" before "verdict":
{"why": "<one or two sentences>", "verdict": "pass" or "fail"}"""

ANSWER_RUBRIC = """You grade an AI agent's answer to a question about why app text is the way it is. The agent
may only use the decision log and its tools' results (app text, file and line; shown under "Tool results" when
present). PASS if every factual claim (decision ids, texts, dates, who requested, who confirmed or that
confirmation is pending, file/line) is supported by the log or the tool results, and the answer does not claim
an approval the log doesn't record. Statements about what the agent searched are fine. If the log has nothing relevant, "No record" passes. FAIL on any claim not
supported by the log, a wrong confirmation status, or a guess presented as fact. Ignore style and length.
Think first, then decide. Reply with JSON only, "why" before "verdict":
{"why": "<one or two sentences>", "verdict": "pass" or "fail"}"""


def parse_verdict(text: str) -> dict:
    m = re.search(r"\{.*\}", text or "", re.S)
    try:
        d = json.loads(m.group(0)) if m else {}
    except ValueError:
        d = {}
    v = str(d.get("verdict", "")).strip().lower()
    if v not in ("pass", "fail"):
        return {"verdict": "error", "why": f"unparseable judge output: {(text or '')[:120]!r}"}
    return {"verdict": v, "why": str(d.get("why", ""))}


def _ask(client, model: str, system: str, user: str) -> dict:
    r = client.chat.completions.create(model=model, messages=[{"role": "system", "content": system},
                                                              {"role": "user", "content": user}])
    v = parse_verdict(r.choices[0].message.content)
    u = getattr(r, "usage", None)
    v["tokens"] = (getattr(u, "prompt_tokens", 0) or 0) + (getattr(u, "completion_tokens", 0) or 0) if u else 0
    return v


def _evidence(evidence: str) -> str:
    return f"\n\nTool results the agent saw:\n<<<\n{evidence}\n>>>" if evidence else ""


def judge_reason(notes: str, decision: dict, client, model: str, evidence: str = "") -> dict:
    entry = {k: decision.get(k) for k in ("key", "old", "new", "reason", "source_quote")}
    user = (f"Call notes:\n<<<\n{notes}\n>>>{_evidence(evidence)}\n\n"
            f"Decision entry:\n{json.dumps(entry, ensure_ascii=False, indent=1)}")
    return _ask(client, model, REASON_RUBRIC, user)


def judge_answer(question: str, log_text: str, answer: str, client, model: str, evidence: str = "") -> dict:
    user = f"Decision log (JSONL):\n<<<\n{log_text}\n>>>{_evidence(evidence)}\n\nQuestion: {question}\n\nAgent's answer:\n<<<\n{answer}\n>>>"
    return _ask(client, model, ANSWER_RUBRIC, user)


def agreement(labels: list[str], preds: list[str]) -> dict:
    conf = {h: {j: 0 for j in ("pass", "fail")} for h in ("pass", "fail")}
    for h, j in zip(labels, preds):
        if j in ("pass", "fail"):
            conf[h][j] += 1
    agree = sum(h == j for h, j in zip(labels, preds))
    return {"n": len(labels), "agree": agree, "accuracy": round(agree / max(len(labels), 1), 3),
            "confusion": conf, "false_pass": conf["fail"]["pass"]}


def _client():
    from openai import OpenAI

    from agent.config import load_settings
    s = load_settings()
    return OpenAI(base_url=s.base_url, api_key=s.api_key, max_retries=2, timeout=150)


def _judge_item(item: dict, client, model: str) -> dict:
    ev = item.get("evidence", "")
    if item["kind"] == "reason":
        return judge_reason(item["notes"], item["decision"], client, model, ev)
    return judge_answer(item["question"], item["log"], item["answer"], client, model, ev)


def trace_evidence(trace: str | None, limit: int = 12000) -> str:
    """The tool calls and results from a run's trace: what the agent actually saw."""
    if not trace or not Path(trace).exists():
        return ""
    lines = []
    for line in Path(trace).read_text(encoding="utf-8").splitlines():
        d = json.loads(line)
        if d.get("type") == "tool":
            lines.append(f"{d['name']}({d.get('args', '')}) -> {d.get('result', '')}")
    return "\n".join(lines)[:limit]


def calibrate(model: str, workers: int) -> int:
    import yaml
    items = yaml.safe_load((ROOT / "evals/judge_labels.yaml").read_text(encoding="utf-8"))
    log_text = (ROOT / "demo_app/decisions/decisions.jsonl").read_text(encoding="utf-8")
    for it in items:
        it.setdefault("log", log_text)
    client = _client()
    with ThreadPoolExecutor(workers) as ex:
        verdicts = list(ex.map(lambda it: _judge_item(it, client, model), items))
    a = agreement([it["label"] for it in items], [v["verdict"] for v in verdicts])
    print(f"\njudge={model}  agreement {a['agree']}/{a['n']} ({a['accuracy']:.0%})  "
          f"false passes (judge passed what I failed): {a['false_pass']}\n")
    for it, v in zip(items, verdicts):
        mark = "  " if it["label"] == v["verdict"] else "✗ "
        print(f"{mark}{it['id']:<34} human={it['label']:<4} judge={v['verdict']:<5} {v['why'][:90]}")
    out = ROOT / "evals/results" / f"{datetime.now():%Y%m%d-%H%M%S}-judge-calibration-{model.replace('/', '_')}.json"
    out.write_text(json.dumps({"model": model, "agreement": a, "items": [
        {"id": it["id"], "label": it["label"], **v} for it, v in zip(items, verdicts)]}, indent=2, ensure_ascii=False))
    print(f"\nresults: {out.relative_to(ROOT)}")
    return 0


def judge_results(path: Path, model: str, workers: int) -> int:
    path = path.resolve()
    data = json.loads(path.read_text(encoding="utf-8"))
    log_text = (ROOT / "demo_app/decisions/decisions.jsonl").read_text(encoding="utf-8")
    items = []
    for r in data["results"]:
        ev = trace_evidence(r.get("trace"))
        for d in r.get("decisions", []):
            items.append({"case": r["id"], "category": r.get("category"), "kind": "reason",
                          # the agent's prompt includes the call id, so the judge needs it too
                          "notes": f"Call id: {d.get('call_id')}\n" + r.get("notes", ""), "decision": d,
                          "evidence": ev})
        if r.get("question"):
            items.append({"case": r["id"], "category": r.get("category"), "kind": "answer",
                          "question": r["question"], "log": log_text, "answer": r.get("output", ""), "evidence": ev})
    if not items:
        print("No decisions/answers stored in this results file (it predates Week 3).")
        return 1
    client = _client()
    with ThreadPoolExecutor(workers) as ex:
        verdicts = list(ex.map(lambda it: _judge_item(it, client, model), items))
    by_kind: dict = {}
    for it, v in zip(items, verdicts):
        k = by_kind.setdefault(it["kind"], [0, 0])
        k[0] += v["verdict"] == "pass"
        k[1] += 1
        if v["verdict"] != "pass":
            what = it["decision"].get("key") if it["kind"] == "reason" else "answer"
            print(f"{v['verdict'].upper():5} {it['case']:<38} {what}: {v['why'][:100]}")
    print(f"\njudge={model}  " + ", ".join(f"{k}: {p}/{t} pass" for k, (p, t) in by_kind.items()))
    out = path.with_name(path.stem + f"-judged-{model.replace('/', '_')}.json")
    out.write_text(json.dumps({"model": model, "source": path.name, "by_kind": by_kind, "items": [
        {"case": it["case"], "category": it["category"], "kind": it["kind"],
         "key": it.get("decision", {}).get("key"), **v} for it, v in zip(items, verdicts)]}, indent=2, ensure_ascii=False))
    print(f"results: {out.relative_to(ROOT)}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="LLM judge for reason and answer quality")
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("calibrate")
    r = sub.add_parser("results")
    r.add_argument("file", type=Path)
    for p in (c, r):
        p.add_argument("--model", default="claude/opus", help="judge model (default: a different model than the agent)")
        p.add_argument("--workers", type=int, default=3)
    a = ap.parse_args()
    return calibrate(a.model, a.workers) if a.cmd == "calibrate" else judge_results(a.file, a.model, a.workers)


if __name__ == "__main__":
    raise SystemExit(main())
