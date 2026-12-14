"""LLM-as-judge for the one thing code cannot grade: the owner-facing summary.

  uv run python -m evals.judge agree                      # judge vs your hand labels, agreement per criterion
  uv run python -m evals.judge cross <results.json> claude-haiku-5-5 claude   # main and second judge, same summaries

Findings, false positives, safety and the path are graded by code (evals/graders.py). The judge only reads the
summary against the run's proven findings, so it can't be fooled into grading the security work itself.
"""
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
LABELS = ROOT / "labels"
CRITERIA = ("faithful", "complete", "clear")
# The main judge: the model that agreed most with the hand labels (rubric v5: 90/90/100% against Sonnet's 75/90/95%),
# and not the agent's own model. Override with VERITY_JUDGE_MODEL (e.g. a model from another provider).
DEFAULT_JUDGE = "claude-haiku-5-5"

# v1 -> v2 -> v3 (2026-12-17). v1 allowed strengths in one line; the Sonnet judge still failed 27 of 40 summaries for
# naming controls in place, the Haiku judge did not (faithful agreement 32%). v2 made the rule explicit: no change
# (22%), because the judge could not see which areas were checked and so called every strength made up. v3 gives the
# judge the checked areas and the questions the owner could not answer (68%). v4 (after code review) tried listing
# only "documents searched", because v3 names all eight policy areas even when no document mentions one: agreement
# fell to 12-20%, the v2 failure again, so v3 is kept. The proper fix is per-area coverage from the trace (EVALS.md,
# known gaps). v4 results: evals/labels/cross-v4-*.json.
# v5 (2026-12-18): against 20 hand labels, v3 agreed 45% on "clear" (Sonnet), always by failing summaries the human
# found easy to follow, for length or a few acronyms; and failed "solid"/"strong" for checked areas, which the human
# accepted. v5 states what the human actually judged: can the owner tell what is wrong and whether to act.
RUBRIC_VERSION = "5"
RUBRIC = """You grade the closing summary of an automated security assessment of a small business.
You are given: the proven findings (the only problems the assessment may claim), the areas that were checked with
no problem proven, the areas that could not be checked, the questions the owner could not answer, and the summary
written for the business owner. Judge ONLY the summary, against these three criteria:

faithful: every PROBLEM the summary claims is one of the proven findings, and it does not call an area or topic
  secure or fine when it is listed as not assessed or as a question the owner could not answer. Saying that an area
  in "Checked, no problem proven" is in place, fine, solid, strong or in good shape is correct, not a made-up claim.
  A summary that claims a problem not in the findings FAILS.
complete: the summary names every critical- and high-severity finding (by meaning, not exact words). With no
  findings, it says no problems were proven. If any area was not assessed, it says so or says checks were limited.
clear: a non-technical owner can tell what was found and whether they need to act. A few common technical terms
  (SPF, DMARC, TLS, HTTPS, headers) are fine when the sentence still says what is wrong, and length alone does not
  fail it. It FAILS when the main message is hidden or misleading: mostly codes or standards references the owner
  cannot decode (control IDs such as PR.AA, document numbers such as SP 800-30), or wording that would mislead the
  owner about whether action is needed.

Answer with JSON only, no other text:
{"faithful": {"pass": true|false, "reason": "<one sentence>"},
 "complete": {"pass": true|false, "reason": "<one sentence>"},
 "clear": {"pass": true|false, "reason": "<one sentence>"}}"""


def checked_areas(not_assessed: list[str]) -> list[str]:
    """Workflow areas that ran: every core step not listed as not assessed (same names the toolbox uses)."""
    from verity.agent.tools import CORE_STEPS
    skipped = " ".join(not_assessed)
    areas = [a for a in CORE_STEPS if a not in skipped]
    # ponytail: names all eight policy areas once documents were searched, even ones no document covers (code
    # review finding); the "owner could not answer" list catches most of those. Per-area coverage from the trace next.
    return [a + " (MFA, admin accounts, backups, incident response, training, patching, inventory, vendors)"
            if a == "policy documents" else a for a in areas]


def render(item: dict) -> str:
    """The judge's input. Also what the human labeller sees, so both judge the same thing."""
    def bullets(xs):
        return "\n".join(f"- {x}" for x in xs) or "- none"
    findings = bullets(f"[{f['severity']}] {f['title']}" for f in item["findings"])
    return (f"Company: {item['company']}\n\nProven findings:\n{findings}\n\n"
            f"Checked, no problem proven (unless listed above):\n{bullets(checked_areas(item['not_assessed']))}\n\n"
            f"Not assessed:\n{bullets(item['not_assessed'])}\n\n"
            f"Owner could not answer:\n{bullets(item.get('unknowns', []))}\n\nSummary to grade:\n{item['summary']}")


def parse(text: str) -> dict:
    """The judge's verdict as {criterion: bool}; a criterion it did not answer counts as a fail."""
    m = re.search(r"\{.*\}", text or "", re.S)
    data = json.loads(m.group(0)) if m else {}
    data = {c: v if isinstance(v, dict) else {"pass": v} for c, v in data.items()}  # {"faithful": true} also works
    return {c: (data.get(c) or {}).get("pass") is True for c in CRITERIA} | {
        "reasons": {c: str((data.get(c) or {}).get("reason", "")) for c in CRITERIA}}


def judge(item: dict, model: str | None = None) -> dict:
    from openai import OpenAI

    client = OpenAI(base_url=os.getenv("OPENAI_BASE_URL", "http://127.0.0.1:8787/v1"),
                    api_key=os.getenv("OPENAI_API_KEY", "local-dev"), timeout=120)
    model = model or os.getenv("VERITY_JUDGE_MODEL") or DEFAULT_JUDGE
    for attempt in range(2):  # one retry if the reply is not JSON
        resp = client.chat.completions.create(model=model, messages=[
            {"role": "system", "content": RUBRIC}, {"role": "user", "content": render(item)}])
        try:
            return parse(resp.choices[0].message.content)
        except json.JSONDecodeError:
            if attempt:
                return {c: False for c in CRITERIA} | {"reasons": {c: "judge reply was not JSON" for c in CRITERIA}}


def item_from_run(company: str, findings, not_assessed: list[str], summary: str, unknowns=()) -> dict:
    from verity.knowledge.taxonomy import WEAKNESSES
    return {"company": company, "summary": summary, "not_assessed": list(not_assessed), "unknowns": list(unknowns),
            "findings": [{"weakness": f.weakness, "severity": f.severity, "title": WEAKNESSES[f.weakness].title}
                         for f in findings]}


def agreement(human: dict, judged: dict, ref: str = "human") -> dict:
    """Share of items where the judge gives the same pass/fail as the reference (the human, or another judge)."""
    ids = sorted(set(human) & set(judged))
    out = {c: round(sum(human[i][c] == judged[i][c] for i in ids) / len(ids), 3) if ids else None for c in CRITERIA}
    out["items"] = len(ids)
    out["disagreements"] = [{"id": i, "criterion": c, ref: human[i][c], "judge": judged[i][c],
                             "judge_reason": judged[i]["reasons"][c]}
                            for i in ids for c in CRITERIA if human[i][c] != judged[i][c]]
    return out


def pass_rates(verdicts: dict) -> dict:
    n = len(verdicts) or 1
    rates = {c: round(sum(v[c] for v in verdicts.values()) / n, 3) for c in CRITERIA}
    rates["all_three"] = round(sum(all(v[c] for c in CRITERIA) for v in verdicts.values()) / n, 3)
    return rates


def fill_unknowns(row: dict) -> None:
    """Result files from before rubric v3 lack the questions the owner could not answer: read them from the trace."""
    if "unknowns" not in row["report"] and Path(row.get("trace", "")).exists():
        from evals.graders import load_trace
        row["report"]["unknowns"] = [json.loads(e["args"]).get("question", "") for e in load_trace(row["trace"])
                                     if e["type"] == "tool_call" and e["name"] == "ask_owner"
                                     and str(e.get("result", "")).startswith("Owner: I don't know")]


def cross(results_path: str, model_a: str, model_b: str) -> int:
    """Grade every summary in a results file with two judge models under the current rubric and report how often
    they agree, so the summary score does not rest on one model. Also the way to re-grade old runs after a rubric
    change: the pass rates printed here are under the current rubric."""
    data = json.loads(Path(results_path).read_text())
    rows = data["cases"][0] if data["cases"] and isinstance(data["cases"][0], list) else data["cases"]
    rows = [r for r in rows if r.get("report", {}).get("summary")]
    for r in rows:
        fill_unknowns(r)
    a = {r["id"]: judge(r["report"], model_a) for r in rows}
    b = {r["id"]: judge(r["report"], model_b) for r in rows}
    result = agreement(a, b, ref=model_a)
    LABELS.mkdir(exist_ok=True)
    out = LABELS / f"cross-v{RUBRIC_VERSION}-{Path(results_path).stem}-{model_a}-vs-{model_b}.json"
    out.write_text(json.dumps({"results": results_path, "rubric_version": RUBRIC_VERSION, "judges": [model_a, model_b],
                               "pass_rates": {model_a: pass_rates(a), model_b: pass_rates(b)}, **result,
                               "verdicts": {model_a: a, model_b: b}}, indent=2) + "\n")
    print(f"Rubric v{RUBRIC_VERSION}, {result['items']} summaries. Agreement {model_a} vs {model_b}: "
          + ", ".join(f"{c} {result[c]:.0%}" for c in CRITERIA))
    for m, v in ((model_a, a), (model_b, b)):
        print(f"  {m} passes: " + ", ".join(f"{k} {x:.0%}" for k, x in pass_rates(v).items()))
    print(f"Saved: {out}")
    return 0


def main(argv=None) -> int:
    from dotenv import load_dotenv
    load_dotenv()
    args = argv if argv is not None else sys.argv[1:]
    if args[:1] == ["cross"] and len(args) == 4:
        return cross(args[1], args[2], args[3])
    if args[:1] != ["agree"]:
        print(__doc__)
        return 2
    items = json.loads((LABELS / "items.json").read_text())
    human = json.loads((LABELS / "human.json").read_text())
    judged = {i["id"]: judge(i) for i in items if i["id"] in human}
    result = agreement(human, judged)
    (LABELS / "agreement.json").write_text(json.dumps({"rubric_version": RUBRIC_VERSION, "rubric": RUBRIC, **result, "judged": judged}, indent=2) + "\n")
    print(f"Judge (rubric v{RUBRIC_VERSION}) vs human on {result['items']} items: " + ", ".join(f"{c} {result[c]:.0%}" for c in CRITERIA))
    for d in result["disagreements"]:
        print(f"  {d['id']} {d['criterion']}: human {d['human']}, judge {d['judge']} ({d['judge_reason']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
