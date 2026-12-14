"""LLM-only baseline: the same SOW, the same output fields, one model call.
No extraction contract, no sizing rules, no checker, no retries.

    python -m eval.baseline inputs/sow-halvern-claims.md --out runs/baseline-halvern
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from kit import llm

PROMPT = """Read the SOW below. Size the delivery team the supplier (the company delivering this SOW) needs, write an interview scorecard for each role,
and write onboarding milestones for each role. If the SOW leaves key choices open, set status to "needs_input" and
list open questions. Return ONE JSON object:

{
 "status": "ready" | "needs_input",
 "phases": [{"id": "P1", "name": "...", "start_week": 1, "end_week": 2}],
 "roles": [{"role_family": "<role>", "seniority": "mid|senior|lead", "fte_by_phase": {"P1": 1.0}, "person_weeks": 0, "start_date": "YYYY-MM-DD", "why": "clause"}],
 "total_person_weeks": 0,
 "budget_person_weeks": <SOW estimate / 40, or null>,
 "budget_variance_pct": <number or null>,
 "not_staffed": [{"item": "...", "why": "..."}],
 "open_questions": ["..."],
 "scorecards": [{"role_family": "<role>", "competencies": [{"name": "...", "must_have": true, "question": "...",
    "anchors": {"one": "...", "two": "...", "three": "...", "four": "..."}}], "red_flags": ["..."]}],
 "onboarding": [{"role_family": "<role>", "steps": [{"when": "day_1|week_1|week_2|day_30", "outcome": "...", "evidence_of_done": "..."}]}]
}

Roles (role_family): delivery_manager, tech_lead, frontend_engineer, backend_engineer, mobile_engineer, integration_engineer,
data_engineer, qa_engineer, security_engineer, devops_engineer, ux_designer, ml_engineer, bi_analyst, platform_admin.

Return only the JSON object.

SOW:
<<<
{sow_text}
>>>
"""


# Experiment E2 only: the kit's own writing rules, given to the one-call baseline, to test whether
# the kit's better interview anchors come from the pipeline or just from these instructions.
WRITING_RULES = """
Writing rules for the scorecards and onboarding:
1. 3 to 7 competencies per scorecard; 2 to 4 of them must_have.
2. Questions are specific to this project (name the system, standard or constraint), not generic.
3. Anchors: one = does not meet, two = partly meets, three = meets the bar for this project, four = exceeds.
   Each anchor describes an observable answer ("names X and explains Y"), not an adjective ("good", "strong").
4. Do not add competencies for out-of-scope, later-phase or client-owned items. Do not name any technology
   the SOW does not name. If key choices are open, keep competencies technology-neutral.
5. Onboarding: day_1, week_1, week_2 and day_30 at least, each with a concrete outcome and the evidence that shows it is done.
"""


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("sow", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--model", default="sonnet")
    ap.add_argument("--with-writing-rules", action="store_true", help="experiment E2: add the kit's writing rules")
    a = ap.parse_args(argv)
    a.out.mkdir(parents=True, exist_ok=True)
    log = llm.CallLog()
    system = (Path(__file__).parent.parent / "kit" / "prompts" / "baseline_system.md").read_text(encoding="utf-8")
    prompt = PROMPT.replace("{sow_text}", a.sow.read_text(encoding="utf-8"))
    if a.with_writing_rules:
        prompt = prompt.replace("Return only the JSON object.", WRITING_RULES + "\nReturn only the JSON object.")
    ans = llm.ask(prompt, system, a.model, log, label="baseline")
    data = llm.parse_json(ans)
    (a.out / "baseline.json").write_text(json.dumps(data, indent=2), encoding="utf-8")
    (a.out / "run_log.json").write_text(json.dumps({"cost_usd": log.cost_usd, "seconds": log.calls[0]["seconds"], "model": a.model}, indent=2), encoding="utf-8")
    print(f"baseline written to {a.out}")


if __name__ == "__main__":
    main()
