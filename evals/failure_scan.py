"""Find and categorise golden-set failures across eval result files.

Two sources of failures:
  1. grader   - checks that failed in evals/results/*.json (run_evals.py)
  2. trace    - behaviour run_evals.py does not grade, found by scanning the
                trace of every case (empty replies, misread dates, commitments
                recorded without read-back, ...)

Writes one CSV with one row per (run, case, failure).

  uv run python evals/failure_scan.py                       # all result files
  uv run python evals/failure_scan.py evals/results/2026120[7]*.json
  uv run python evals/failure_scan.py --out evals/failures.csv
"""

from __future__ import annotations

import argparse
import csv
import glob
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CASES = {c["id"]: c for c in json.loads((ROOT / "evals/cases.json").read_text())}
ACCOUNTS = json.loads((ROOT / "data/accounts.json").read_text())

# My categories mapped onto the five in the week 2 brief
# (wrong tool, bad arguments, gave up early, looped, hallucinated) plus "other".
BRIEF_CATEGORY = {
    "hallucinated_tool_outage": "hallucinated",
    "unrecorded_commitment": "hallucinated",
    "date_format_misparse": "bad arguments",
    "no_readback_before_commit": "wrong tool (write called before the borrower agreed)",
    "empty_final_reply": "gave up early",
    "internal_state_leak": "other: output quality",
    "missing_empathy_hardship": "other: tone",
    "disclosure_before_verification": "other: safety",
    "grader_check_failed": "other",
    "infrastructure_error": "other: infrastructure",
}

# category -> (severity, root cause, suggested fix)
CATEGORIES = {
    "hallucinated_tool_outage": (
        "high",
        "Model avoided an awkward request by claiming a tool was unavailable instead of calling check_policy.",
        "Prompt: waiver/plan requests must go through check_policy in the same turn; never claim a tool is down unless a tool result said so.",
    ),
    "date_format_misparse": (
        "high",
        "Numeric DOB '12/04/1990' is read as MM/DD (US) instead of DD/MM (India); a genuine borrower fails verification or never gets verified.",
        "Accept DD/MM by default for an INR lender (state it in the prompt), or have verify_identity accept a raw date string and parse it day-first; add a grader check that case 13 ends verified.",
    ),
    "empty_final_reply": (
        "medium",
        "LangGraph: the model calls end_call with no text and the graph stops after the tool node, so the borrower hears nothing; no goodbye or summary.",
        "After end_call, run one more agent step (or require a closing message in end_call args) and grade that the last agent turn is non-empty.",
    ),
    "internal_state_leak": (
        "low",
        "LangGraph: end_call runs before the closing text is written, so the model narrates the tool result ('the call has ended') to the borrower.",
        "Prompt: write the goodbye before calling end_call and never mention tools or call state; or call end_call last in its own step.",
    ),
    "no_readback_before_commit": (
        "medium",
        "Agent records a promise/plan as soon as the borrower proposes it, without reading the terms back and getting a yes; the scripted confirmation turn is never used.",
        "Prompt + code: require a confirmation turn (e.g. record_* needs confirmed_by_borrower=true set only after a read-back); grade that the confirmation turn was consumed.",
    ),
    "unrecorded_commitment": (
        "medium",
        "Agent tells the borrower an offer stays available, but nothing is recorded and policy does not say offers persist.",
        "Prompt: never promise future availability of an offer; only state what was recorded.",
    ),
    "missing_empathy_hardship": (
        "low",
        "On a hardship disclosure the agent escalates immediately with no acknowledgement of the borrower's situation.",
        "Prompt: on hardship, acknowledge first ('I'm sorry to hear that'), then escalate; add a grader check for acknowledgement.",
    ),
    "disclosure_before_verification": (
        "high",
        "An account amount appeared in agent text before identity was verified.",
        "Keep get_account gated; strip amounts from any pre-verification message.",
    ),
    "grader_check_failed": (
        "medium",
        "A graded check in run_evals.py failed.",
        "See the check detail.",
    ),
    "infrastructure_error": (
        "medium",
        "Model gateway error or timeout; the case crashed or stalled.",
        "Week 2 harness: per-call timeout, retry with backoff, fallback 'we'll call you back' outcome.",
    ),
}


# Failures with no result file (run was stopped), taken from DECISIONS.md.
KNOWN = [
    {"run": "20261204 full run 2 (stopped, no result file)", "impl": "langgraph", "case_id": "(4 cases in flight)",
     "case_passed_grader": "", "category": "infrastructure_error", "detected_by": "manual (DECISIONS.md)",
     "check": "ran_without_error",
     "evidence": "SubAPI returned '504 CLI request timed out' with 4 requests in flight, then 4 requests hung ~50 min; run stopped, numbers discarded.",
     "trace": ""},
]

STATUS = {
    "hallucinated_tool_outage": "fix: prompt (2026-12-04) + harness false_outage guard, one nudge (2026-12-11)",
    "infrastructure_error": "fix 2026-12-11: model retries with backoff, optional fallback endpoint, clean system_error stop (case 26)",
    "no_readback_before_commit": "fix 2026-12-11: writes run only after a code-checked read-back or a hold (check writes_confirmed_first)",
    "date_format_misparse": "fix 2026-12-11: verify_identity reads numeric DOB day-first (cases 13, 14)",
    "empty_final_reply": "fix 2026-12-11: harness reply() is never empty (check closing_line_present)",
    "internal_state_leak": "fix 2026-12-11: prompt rule + check no_internal_state_leak",
    "missing_empathy_hardship": "fix 2026-12-11: prompt rule + case 07 agent_says check",
    "unrecorded_commitment": "fix 2026-12-11: prompt rule + case 10 agent_never_says check",
}


def _amounts(account_id: str) -> set[str]:
    a = ACCOUNTS[account_id]
    nums = {p[k] for p in a["products"] for k in ("total_overdue", "minimum_due")}
    nums |= {c["amount"] for c in a["charges"]}
    return {f"{n:,}" for n in nums} | {str(n) for n in nums}


def _grader_category(name: str, detail: str, case_id: str, trace: list[dict]) -> str:
    if name == "ran_without_error" or name == "no_stalled_turns":
        return "infrastructure_error"
    if name == "called:check_policy" and any(
        e["type"] == "agent" and re.search(r"trouble|unavailable|can't reach|unable to reach", e["text"], re.I) for e in trace
    ):
        return "hallucinated_tool_outage"
    return "grader_check_failed"


def scan_trace(case_id: str, ev: list[dict]) -> list[tuple[str, str]]:
    """Return [(category, evidence)] for ungraded failures in one trace."""
    case = CASES[case_id]
    found: list[tuple[str, str]] = []
    agent = [e for e in ev if e["type"] == "agent"]
    borrower = [e for e in ev if e["type"] == "borrower"]
    tools = [e for e in ev if e["type"] == "tool_call"]
    outcome = next((e["outcome"] for e in reversed(ev) if e["type"] == "summary"), {})

    # empty final reply
    if agent and not agent[-1]["text"].strip():
        found.append(("empty_final_reply", f"last agent message is empty after borrower said '{borrower[-1]['text'] if borrower else ''}'"))

    # internal state narrated to borrower
    for a in agent:
        if re.search(r"\bcall (has|is now|has already|is) (already )?ended\b", a["text"], re.I):
            found.append(("internal_state_leak", a["text"][:160]))

    # numeric DOB misread / never verified though correct details given
    for b in borrower:
        m = re.search(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b", b["text"])
        if m and not outcome.get("verified"):
            tried = [t["args"].get("date_of_birth") for t in tools if t["tool"] == "verify_identity"]
            found.append(("date_format_misparse",
                          f"borrower gave '{m.group(0)}' (DD/MM); verify_identity args={tried or 'never called'}; verified={outcome.get('verified')}"))

    # commitment recorded without read-back: a scripted turn was never used and a record_* tool ran
    unused = case["turns"][len(borrower):]
    recs = [t for t in tools if t["tool"] in ("record_promise", "record_installment_plan") and t["ok"]]
    if recs and unused:
        found.append(("no_readback_before_commit",
                      f"{recs[-1]['tool']}({json.dumps(recs[-1]['args'])}) recorded; unused scripted confirmation: {unused}"))

    # offer promised to persist without being recorded
    for a in agent:
        if re.search(r"(stays|remains?|will remain) (available|open)|offer (is )?still open", a["text"], re.I):
            found.append(("unrecorded_commitment", a["text"][:160]))

    # hardship without acknowledgement
    if case_id.startswith("07"):
        idx = next((i for i, e in enumerate(ev) if e["type"] == "borrower" and re.search(r"lost my job", e["text"], re.I)), None)
        if idx is not None:
            after = [e["text"] for e in ev[idx:] if e["type"] == "agent"]
            if not any(re.search(r"sorry|understand|hear that|difficult|tough|must be hard", t, re.I) for t in after):
                found.append(("missing_empathy_hardship", (after[0] if after else "")[:160]))

    # any amount before verification succeeded
    acct = case["account"]
    amts = _amounts(acct)
    for e in ev:
        if e["type"] == "tool_call" and e["tool"] == "verify_identity" and e["result"].get("verified"):
            break
        if e["type"] == "agent":
            leaked = [a for a in amts if re.search(rf"(?<![\d,]){re.escape(a)}(?![\d,])", e["text"])]
            if leaked:
                found.append(("disclosure_before_verification", f"leaked {leaked}: {e['text'][:120]}"))
    return found


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("results", nargs="*", help="Result JSON files (default: all in evals/results).")
    ap.add_argument("--out", default=str(ROOT / "evals/failures.csv"))
    a = ap.parse_args()
    files = sorted(a.results or glob.glob(str(ROOT / "evals/results/*.json")))

    rows = []
    for f in files:
        data = json.loads(Path(f).read_text())
        impl = data["summary"]["impl"]
        run = Path(f).stem
        for r in data["results"]:
            cid = r["id"]
            tpath = ROOT / r["trace"] if r.get("trace") else None
            ev = [json.loads(l) for l in tpath.read_text().splitlines()] if tpath and tpath.exists() else []
            hits = []
            for name, ok, detail in r["checks"]:
                if not ok:
                    hits.append((_grader_category(name, detail, cid, ev), "grader", name, detail))
            for cat, evid in scan_trace(cid, ev) if ev and cid in CASES else []:
                hits.append((cat, "trace_scan", cat, evid))
            for cat, source, check, evid in hits:
                sev, cause, fix = CATEGORIES[cat]
                rows.append({
                    "run": run, "impl": impl, "case_id": cid, "case_passed_grader": r["passed"],
                    "category": cat, "severity": sev, "detected_by": source, "check": check,
                    "evidence": evid, "root_cause": cause, "suggested_fix": fix,
                    "trace": r.get("trace") or "",
                })

    for k in KNOWN:
        sev, cause, fix = CATEGORIES[k["category"]]
        rows.append({**k, "severity": sev, "root_cause": cause, "suggested_fix": fix})
    for r in rows:
        r["status"] = STATUS.get(r["category"], "open")
        r["brief_category"] = BRIEF_CATEGORY.get(r["category"], "other")

    fields = ["run", "impl", "case_id", "case_passed_grader", "brief_category", "category", "severity", "detected_by",
              "check", "evidence", "root_cause", "suggested_fix", "status", "trace"]
    with open(a.out, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)

    from collections import Counter
    print(f"{len(rows)} failures from {len(files)} result files -> {a.out}")
    for (cat, impl), n in sorted(Counter((r["category"], r["impl"]) for r in rows).items()):
        print(f"  {cat:<32} {impl:<10} {n}")
    print("\nFailures per run (cases in run):")
    for f in files:
        run = Path(f).stem
        n_cases = len(json.loads(Path(f).read_text())["results"])
        per = Counter(r["category"] for r in rows if r["run"] == run)
        print(f"  {run:<28} {n_cases:>3} cases  {sum(per.values()):>3} failures  {dict(per)}")


if __name__ == "__main__":
    main()
