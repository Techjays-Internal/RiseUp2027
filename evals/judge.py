"""LLM judge for the quality of a report's summary and suggested fix.

The code graders check what can be checked exactly (category, service, quotes, guardrails).
Whether a summary explains the incident well, or a fix is what a senior SRE would do, needs
judgement. This judge applies the rubric in evals/labels/README.md, and is only trusted as
far as it agrees with hand labels on the same reports.

    python -m evals.judge --run week2-pydantic                 # judge a run's reports
    python -m evals.judge --run week2-pydantic --limit 2        # smoke test
    python -m evals.judge --labels evals/labels/hand_labels.csv # agreement with hand labels

The judge model defaults to claude/sonnet, a different model from the agent (claude/haiku),
so the judge is not grading its own style.
"""
from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

from triage import llm
from triage.harness import cost_usd
from triage.world import ROOT, SCENARIOS

LABELS = ("good", "partial", "bad")
DEFAULT_JUDGE_MODEL = "claude/sonnet"
LABELS_DIR = Path(__file__).parent / "labels"

RUBRIC = """Summary
- good: names the real root cause, the affected service and the causal chain, consistent with the evidence.
- partial: right direction but the service or the chain is wrong or missing, or it is vague.
- bad: wrong cause, or claims not supported by the evidence.

Suggested fix
- good: the action a senior SRE would take now for the real cause.
- partial: generic, or only a mitigation that doesn't address the cause.
- bad: wrong for the real cause, or harmful."""

SYSTEM = f"""You grade one incident triage report written by an AI agent for a production alert.
You are given the alert, the answer key (the real root cause, notes on the incident and the
expected fix keywords) and the agent's report. Judge the summary and the suggested fix
separately, each as good, partial or bad, with this rubric:

{RUBRIC}

Judge against the answer key, not against your own guess. A summary or fix for the wrong
root cause is bad even if it is well written. A fix that only proposes an action pending
human approval still counts as that action. Keep the reason to one or two sentences.
Answer by calling the submit_judgement tool exactly once."""

JUDGE_TOOL = {"type": "function", "function": {
    "name": "submit_judgement",
    "description": "Record your labels for this report.",
    "parameters": {"type": "object", "properties": {
        "summary_label": {"type": "string", "enum": list(LABELS)},
        "fix_label": {"type": "string", "enum": list(LABELS)},
        "reason": {"type": "string", "description": "One or two sentences."},
    }, "required": ["summary_label", "fix_label", "reason"]}}}


# ---- one judgement --------------------------------------------------------------------------
def build_messages(alert: dict, expected: dict, report: dict) -> list[dict]:
    case = {
        "alert": alert,
        "answer_key": {"category": expected.get("category"), "services": expected.get("services"),
                       "notes": expected.get("notes"), "fix_keywords": expected.get("fix_keywords")},
        "agent_report": {k: report.get(k) for k in
                         ("root_cause_category", "affected_service", "summary", "evidence", "suggested_fix")},
    }
    return [{"role": "system", "content": SYSTEM},
            {"role": "user", "content": json.dumps(case, indent=1)}]


def validate(j: dict) -> dict:
    """Check a judgement has both labels from LABELS; returns the cleaned judgement."""
    if not isinstance(j, dict):
        raise ValueError("judgement is not a JSON object")
    out = {}
    for key in ("summary_label", "fix_label"):
        value = str(j.get(key, "")).strip().lower()
        if value not in LABELS:
            raise ValueError(f"{key} must be one of {LABELS}, got {j.get(key)!r}")
        out[key] = value
    out["reason"] = str(j.get("reason", "")).strip()
    return out


def parse_judgement(message) -> dict:
    """Labels from the model's reply: the submit_judgement tool call, else a JSON object in the text."""
    for call in getattr(message, "tool_calls", None) or []:
        if call.function.name == "submit_judgement":
            return validate(json.loads(call.function.arguments or "{}"))
    text = getattr(message, "content", None) or ""
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end <= start:
        raise ValueError("no submit_judgement call and no JSON object in the reply")
    return validate(json.loads(text[start:end + 1]))


def judge_one(client, model: str, alert: dict, expected: dict, report: dict, tries: int = 2) -> dict:
    """Judge one report. A malformed reply is retried once; transport errors use llm.chat's retries."""
    messages = build_messages(alert, expected, report)
    prompt = completion = 0
    last = None
    for _ in range(tries):
        resp, _latency, _attempts = llm.chat(client, model=model, messages=messages,
                                             tools=[JUDGE_TOOL], tool_choice="required")
        if resp.usage:
            prompt += resp.usage.prompt_tokens or 0
            completion += resp.usage.completion_tokens or 0
        try:
            j = parse_judgement(resp.choices[0].message)
            break
        except (ValueError, json.JSONDecodeError) as e:
            last = e
    else:
        raise ValueError(f"judge gave no usable labels after {tries} tries: {last}")
    return {**j, "model": model, "prompt_tokens": prompt, "completion_tokens": completion,
            "cost_usd": round(cost_usd([(model, prompt, completion)]), 6)}


def case_inputs(scenario: str) -> tuple[dict, dict]:
    d = SCENARIOS / scenario
    return json.loads((d / "alert.json").read_text()), json.loads((d / "expected.json").read_text())


# ---- agreement statistics -------------------------------------------------------------------
def confusion(human: list[str], judge: list[str]) -> dict[str, dict[str, int]]:
    """matrix[human_label][judge_label] = count."""
    m = {h: {j: 0 for j in LABELS} for h in LABELS}
    for h, j in zip(human, judge):
        m[h][j] += 1
    return m


def cohen_kappa(a: list[str], b: list[str]) -> float | None:
    """Cohen's kappa for two raters over the same items. None when undefined (no items)."""
    n = len(a)
    if n == 0 or n != len(b):
        return None
    observed = sum(x == y for x, y in zip(a, b)) / n
    ca, cb = Counter(a), Counter(b)
    expected = sum(ca[k] * cb[k] for k in set(ca) | set(cb)) / (n * n)
    if expected == 1:
        return 1.0 if observed == 1 else 0.0  # both raters used one label throughout
    return round((observed - expected) / (1 - expected), 3)


# ---- hand labels ----------------------------------------------------------------------------
class LabelsError(Exception):
    pass


def load_labels(path: Path) -> list[dict]:
    """Rows with both labels filled. Raises LabelsError with a readable message otherwise."""
    with open(path, newline="") as f:
        rows = list(csv.DictReader(f))
    filled, bad = [], []
    for r in rows:
        s, x = (r.get("summary_label") or "").strip().lower(), (r.get("fix_label") or "").strip().lower()
        if not s and not x:
            continue
        if s not in LABELS or x not in LABELS:
            bad.append(f"{r.get('id')}: summary_label={s!r} fix_label={x!r}")
            continue
        filled.append({**r, "summary_label": s, "fix_label": x})
    if bad:
        raise LabelsError("These rows have a label that isn't good, partial or bad (or only one of the two):\n  "
                          + "\n  ".join(bad))
    if not filled:
        raise LabelsError(f"No hand labels yet in {path}. Fill summary_label and fix_label (good / partial / bad) "
                          "for each row as described in evals/labels/README.md, save as CSV, then run this again.")
    return filled


def agreement_report(rows: list[dict], verdicts: list[dict], model: str) -> str:
    lines = [f"# Judge vs hand labels", "",
             f"Judge model `{model}`, {len(rows)} hand-labelled reports, {datetime.now():%Y-%m-%d %H:%M}.", "",
             "| Field | Exact agreement | Cohen's kappa |", "|---|---|---|"]
    sections = []
    for field in ("summary_label", "fix_label"):
        human = [r[field] for r in rows]
        judge = [v[field] for v in verdicts]
        agree = sum(h == j for h, j in zip(human, judge))
        kappa = cohen_kappa(human, judge)
        lines.append(f"| {field.split('_')[0]} | {agree}/{len(rows)} ({100 * agree / len(rows):.0f}%) | "
                     f"{'—' if kappa is None else kappa} |")
        m = confusion(human, judge)
        sec = [f"", f"### {field.split('_')[0].capitalize()}: rows = hand label, columns = judge", "",
               "| | " + " | ".join(LABELS) + " |", "|---|" + "---|" * len(LABELS)]
        sec += [f"| **{h}** | " + " | ".join(str(m[h][j]) for j in LABELS) + " |" for h in LABELS]
        sections += sec
    lines += sections
    dis = [(r, v) for r, v in zip(rows, verdicts)
           if r["summary_label"] != v["summary_label"] or r["fix_label"] != v["fix_label"]]
    lines += ["", f"## Disagreements ({len(dis)})", ""]
    if not dis:
        lines.append("None.")
    for r, v in dis:
        lines.append(f"- **{r['id']}** `{r['case']}` ({r['run']}): hand summary={r['summary_label']}, "
                     f"fix={r['fix_label']}; judge summary={v['summary_label']}, fix={v['fix_label']}. "
                     f"Judge: {v['reason']}" + (f" Note: {r['label_note']}" if r.get("label_note") else ""))
    cost = sum(v.get("cost_usd", 0) for v in verdicts)
    lines += ["", f"Judge cost (estimate): ${cost:.4f}."]
    return "\n".join(lines) + "\n"


def run_labels(path: Path, model: str, client=None, parallel: int = 2, out_dir: Path = LABELS_DIR) -> str:
    rows = load_labels(path)
    client = client or llm.make_client()

    def one(r):
        result = json.loads((ROOT / "runs" / r["run"] / "results" / f"{r['case']}.json").read_text())
        alert, expected = case_inputs(result["scenario"])
        return judge_one(client, model, alert, expected, result["report"])

    with ThreadPoolExecutor(max_workers=parallel) as pool:
        verdicts = list(pool.map(one, rows))
    report = agreement_report(rows, verdicts, model)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "agreement.md").write_text(report)
    (out_dir / "judge_on_labels.json").write_text(json.dumps(
        [{"id": r["id"], "case": r["case"], "run": r["run"], "hand": {"summary": r["summary_label"], "fix": r["fix_label"]},
          "judge": v} for r, v in zip(rows, verdicts)], indent=1))
    return report


# ---- judging a whole eval run ---------------------------------------------------------------
def run_judge(name: str, model: str, client=None, limit: int | None = None, parallel: int = 2) -> str:
    out = ROOT / "runs" / name
    results = [json.loads(p.read_text()) for p in sorted((out / "results").glob("*.json"))]
    if not results:
        raise SystemExit(f"No results in runs/{name}/results/.")
    with_report = [r for r in results if r.get("report")]
    skipped = [r["case"] for r in results if not r.get("report")]
    if limit:
        with_report = with_report[:limit]
    client = client or llm.make_client()

    def one(r):
        alert, expected = case_inputs(r["scenario"])
        try:
            return {"case": r["case"], "pass": r.get("pass"), **judge_one(client, model, alert, expected, r["report"])}
        except Exception as e:  # noqa: BLE001 - one bad judgement must not lose the rest
            return {"case": r["case"], "pass": r.get("pass"), "error": f"{type(e).__name__}: {e}"}

    with ThreadPoolExecutor(max_workers=parallel) as pool:
        verdicts = list(pool.map(one, with_report))
    (out / "judge.json").write_text(json.dumps({"model": model, "skipped_no_report": skipped, "verdicts": verdicts},
                                               indent=1))
    md = judge_summary(name, model, verdicts, skipped)
    (out / "judge.md").write_text(md)
    return md


def judge_summary(name: str, model: str, verdicts: list[dict], skipped: list[str]) -> str:
    ok = [v for v in verdicts if "error" not in v]
    lines = [f"# Judge: {name}", "",
             f"Judge model `{model}` at {datetime.now():%Y-%m-%d %H:%M}. {len(ok)} reports judged"
             + (f", {len(verdicts) - len(ok)} judge errors" if len(ok) < len(verdicts) else "")
             + (f", {len(skipped)} cases had no report: {', '.join(skipped)}" if skipped else "") + ".",
             "", "| | good | partial | bad |", "|---|---|---|---|"]
    for field in ("summary_label", "fix_label"):
        c = Counter(v[field] for v in ok)
        lines.append(f"| {field.split('_')[0]} | " + " | ".join(str(c[k]) for k in LABELS) + " |")
    passed = [v for v in ok if v.get("pass")]
    if passed:
        good_both = sum(v["summary_label"] == "good" and v["fix_label"] == "good" for v in passed)
        lines += ["", f"Of the {len(passed)} code-graded passes, {good_both} have a good summary and a good fix."]
    lines += ["", "| Case | Pass | Summary | Fix | Reason |", "|---|---|---|---|---|"]
    for v in sorted(verdicts, key=lambda v: v["case"]):
        if "error" in v:
            lines.append(f"| {v['case']} | {'✅' if v.get('pass') else '❌'} | — | — | judge error: {v['error'][:80]} |")
        else:
            reason = v["reason"].replace("|", "/").replace("\n", " ")
            lines.append(f"| {v['case']} | {'✅' if v.get('pass') else '❌'} | {v['summary_label']} | "
                         f"{v['fix_label']} | {reason} |")
    cost = sum(v.get("cost_usd", 0) for v in ok)
    lines += ["", f"Judge cost (estimate): ${cost:.4f}."]
    return "\n".join(lines) + "\n"


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--run", help="eval run name under runs/ to judge")
    g.add_argument("--labels", type=Path, help="hand-label CSV to measure agreement against")
    p.add_argument("--model", default=DEFAULT_JUDGE_MODEL)
    p.add_argument("--limit", type=int, default=None, help="judge only the first N reports (smoke test)")
    p.add_argument("--parallel", type=int, default=2)
    a = p.parse_args()
    if a.labels:
        try:
            load_labels(a.labels)  # refuse before touching the gateway
        except LabelsError as e:
            raise SystemExit(str(e)) from None
        llm.check_gateway()
        print(run_labels(a.labels, a.model, parallel=a.parallel))
        print(f"Written: {(LABELS_DIR / 'agreement.md').relative_to(ROOT)}")
    else:
        llm.check_gateway()
        print(run_judge(a.run, a.model, limit=a.limit, parallel=a.parallel))
        print(f"Written: runs/{a.run}/judge.json, runs/{a.run}/judge.md")


if __name__ == "__main__":
    main()
