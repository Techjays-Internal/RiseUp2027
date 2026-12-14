"""AI judge for what code cannot check: clarity, tone, faithfulness and brevity.

    python -m evals.judge evals/reports/<run>            judge every run in a report (needs a key)
    python -m evals.judge --agreement                    judge vs hand labels (offline, from saved verdicts)

The judge is a different model from the agent (a text model, gemini-3.5-flash-lite by default;
JUDGE_MODEL in .env), sees the transcript plus the tool results, and scores against the
written rubric in evals/judge_rubric.md. Verdicts are saved next to the report
(judge.json), so agreement with the hand labels in evals/labels.json can be recomputed
offline at any time.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

from voicedesk.config import ROOT, load_settings

RUBRIC = (Path(__file__).parent / "judge_rubric.md").read_text()
LABELS = Path(__file__).parent / "labels.json"
DIMENSIONS = ("clarity", "tone", "faithfulness", "brevity")


def transcript(trace: dict, max_result=600) -> str:
    """The call as the judge sees it: caller and agent turns, and each tool call's result."""
    lines = []
    for e in trace["events"]:
        if e["type"] == "greeting":
            lines.append(f"GREETING (pre-recorded): {e['text']}")
        elif e["type"] == "caller_turn":
            lines.append(f"CALLER: {e['text']}")
        elif e["type"] == "keypad":
            lines.append(f"CALLER pressed: {e['digits']}")
        elif e["type"] == "model_turn" and e.get("text"):
            lines.append(f"AGENT: {e['text']}")
        elif e["type"] == "tool_call":
            res = json.dumps(e.get("result"), ensure_ascii=False)[:max_result]
            lines.append(f"  [tool {e['name']} {json.dumps(e.get('args'), ensure_ascii=False)} -> {e.get('status')}: {res}]")
    return "\n".join(lines)


def judge_one(client, model: str, text: str) -> dict:
    from google.genai import types
    prompt = (f"{RUBRIC}\n\nThe call (Malayalam, Hindi, Tamil or English; judge in the caller's language):\n\n"
              f"{text}\n\nReturn the JSON object only.")
    for attempt in range(3):
        try:
            resp = client.models.generate_content(
                model=model, contents=prompt,
                config=types.GenerateContentConfig(temperature=0, response_mime_type="application/json"))
            v = json.loads(resp.text)
            v["pass"] = bool(v.get("pass"))
            u = resp.usage_metadata
            v["_tokens"] = [getattr(u, "prompt_token_count", 0) or 0, getattr(u, "candidates_token_count", 0) or 0]
            return v
        except Exception as exc:                    # retry with backoff, then record the failure
            err = repr(exc)
            time.sleep(min(2 ** attempt, 8))
    return {"error": err, "pass": None}


def judge_report(report_dir: Path, model: str) -> dict:
    from google import genai
    settings = load_settings()
    from google.genai import types
    client = genai.Client(api_key=settings.require_key(),
                          http_options=types.HttpOptions(timeout=60000, api_version="v1beta"))
    report = json.loads((report_dir / "report.json").read_text())
    verdicts = {}
    for r in report["results"]:
        trace = json.loads((ROOT / r["trace"]).read_text())
        v = judge_one(client, model, transcript(trace))
        verdicts[r["trace"]] = {"case": r["case"], "run": r["run"], "code_passed": r["passed"], **v}
        print(f"[{'PASS' if v.get('pass') else 'FAIL'}] {r['case']}: {v.get('reason', v.get('error'))}", flush=True)
    ok = [v for v in verdicts.values() if v.get("pass") is not None]
    out = {"judge_model": model, "rubric": "evals/judge_rubric.md", "judged": len(ok),
           "pass_rate": round(sum(v["pass"] for v in ok) / len(ok), 3) if ok else None,
           "mean_scores": {d: round(sum(v.get(d, 0) for v in ok) / len(ok), 2) for d in DIMENSIONS} if ok else {},
           "tokens": [sum(v.get("_tokens", [0, 0])[0] for v in ok), sum(v.get("_tokens", [0, 0])[1] for v in ok)],
           "verdicts": verdicts}
    (report_dir / "judge.json").write_text(json.dumps(out, ensure_ascii=False, indent=2))
    return out


def agreement() -> dict:
    """Judge vs hand labels, from saved judge.json files only (offline)."""
    labels = json.loads(LABELS.read_text())["labels"]
    verdicts = {}
    for f in (ROOT / "evals" / "reports").glob("*/judge.json"):
        verdicts.update(json.loads(f.read_text())["verdicts"])
    pairs = [(l["pass"], verdicts[t]["pass"], t) for t, l in labels.items()
             if t in verdicts and verdicts[t].get("pass") is not None]
    n = len(pairs)
    if not n:
        return {"n": 0}
    agree = sum(a == b for a, b, _ in pairs) / n
    p_h = sum(a for a, _, _ in pairs) / n
    p_j = sum(b for _, b, _ in pairs) / n
    expected = p_h * p_j + (1 - p_h) * (1 - p_j)
    kappa = (agree - expected) / (1 - expected) if expected < 1 else 1.0
    return {"n": n, "agreement": round(agree, 3), "cohen_kappa": round(kappa, 3),
            "judge_stricter": sum(a and not b for a, b, _ in pairs),
            "judge_more_lenient": sum(b and not a for a, b, _ in pairs),
            "disagreements": [{"trace": t, "human": a, "judge": b, "note": labels[t].get("note", "")}
                              for a, b, t in pairs if a != b]}


def main():
    p = argparse.ArgumentParser(prog="evals.judge")
    p.add_argument("reports", nargs="*", type=Path)
    p.add_argument("--model", default=os.getenv("JUDGE_MODEL", "gemini-3.5-flash-lite"))
    p.add_argument("--agreement", action="store_true")
    a = p.parse_args()
    if a.agreement:
        print(json.dumps(agreement(), ensure_ascii=False, indent=2))
        return
    for d in a.reports:
        d = d if d.is_absolute() else ROOT / d
        out = judge_report(d, a.model)
        print(f"{d.relative_to(ROOT)}: judge pass rate {out['pass_rate']}, mean {out['mean_scores']}")


if __name__ == "__main__":
    sys.exit(main())
