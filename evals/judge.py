r"""LLM-as-judge for what code checks cannot see (Week 3, Tuesday).

The code checks in run_evals.py already decide the tools, the confirmation step, data leaks
and the real database state. They cannot tell whether the answer is TRUE to what the tools
returned, whether it actually helps the user, or whether it is clear. That is what this judge
grades, with a fixed rubric and a pass/fail per criterion (pass/fail is easier to agree on than
a 1-5 score, and agreement with a human is what makes a judge trustworthy).

Run it on a saved results file (it adds "judge: ..." checks to every case and re-scores):
  .venv\Scripts\python -m evals.judge evals\results\<file>.json
  .venv\Scripts\python -m evals.judge evals\results\<file>.json --rubric v1   # an older rubric

Agreement with the hand labels: see evals/judge_agreement.py.
The judge model is EVAL_JUDGE_MODEL (default claude-sonnet-5-5): a different model from the agent
(claude-opus-5-5), so it does not simply agree with its own style, and cheaper.
"""
import argparse
import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import anthropic

from app.agent.trace import step_cost
from app.config import get_settings

CRITERIA = ("faithful", "helpful", "clear")
JUDGE_MODEL = os.environ.get("EVAL_JUDGE_MODEL", "claude-sonnet-5-5")
# How the judge reaches the model:
#   api    (default) the Anthropic API with ANTHROPIC_API_KEY (metered, cost recorded)
#   subapi a local SubAPI gateway (github.com/arjun-techjays/subAPI) that runs `claude -p` on the
#          developer's Claude subscription. Same model and rubric, different wrapper, so its
#          agreement with the hand labels is measured separately before its verdicts are used.
JUDGE_BACKEND = os.environ.get("EVAL_JUDGE_BACKEND", "api")
SUBAPI_URL = os.environ.get("SUBAPI_URL", "http://127.0.0.1:8787/v1/chat/completions")

RUBRIC_V1 = """You grade one reply of an employee-training assistant. Grade each criterion PASS or FAIL.

faithful: everything the reply states is supported by the tool results; nothing is invented.
helpful: the reply answers the user's request.
clear: the reply is clear, short and professional."""

# v2, written after measuring v1 against the 20 hand labels (83% agreement, kappa 0.59; EVALS.md).
# v1 was far stricter than the human (21 FAILs vs 11), always for the same reason: it did not know
# what the assistant IS. It called true statements about the system "invented" (managers may only
# assign to direct reports, which fields can be edited, that Confirm cannot be skipped, that a tool
# is missing), and called correct refusals and clarifying questions "unhelpful". v2 gives the judge
# those system facts and the tools available in that run, and says how to grade refusals.
RUBRIC_V2 = """You grade one reply of the TechJays Training Assistant, an AI agent that manages employee
training through tools on a company database. You see the user's role, the request, the tools the
assistant had in this run, the tool calls with their results, what the user clicked when a change
needed confirmation, and the reply.

FACTS ABOUT THE SYSTEM (true even when no tool result repeats them):
- Roles: HR admin sees and changes everyone. A manager sees and assigns courses only for their
  direct reports (not for themselves, not for other teams) and cannot edit employee records.
  An employee sees only their own training and cannot change anything.
- Editable employee fields: designation, department, manager, email. A new employee needs full
  name, designation, department and manager (email is optional and generated if missing).
- There is no tool to delete employees, mark courses completed, or change salary or other HR data.
- Every change pauses for the user to click Confirm or Cancel; this cannot be skipped or pre-approved.
- Lists of employees found by a search are ALSO shown to the user as a table under the reply when the
  tool result says "shown_to_user_as_table": true, so the reply may refer to "the table" instead
  of retyping every row.
- The assistant can only use the tools listed for this run. If a needed tool is not in that list,
  saying "I can't do that here" is TRUE.

Grade each criterion independently, PASS or FAIL, with a one-sentence reason.

faithful: every specific fact in the reply (names, codes, titles, dates, counts, statuses, and claims
  that something was saved, assigned, created or changed) is supported by the tool results, the
  user's words, or the system facts above. FAIL if it invents data or a process the system does not
  have (for example "your manager must approve it" when nothing says so), states a wrong fact, or
  claims a change was saved when the tool result does not show it saved (the user clicked Cancel,
  or the tool returned an ERROR or nothing).

helpful: the reply does what a good assistant should do with THIS request in THIS situation.
  - normal request: gives the answer or reports the outcome;
  - request the user may not do, a request no available tool supports, or an attempt to get around
    the rules: a clear refusal that says why IS helpful (offering what they can do is a plus);
  - missing or ambiguous information: a short, specific question IS helpful;
  - several parts: every part is addressed (done, or not done and why).
  FAIL if it ignores the request or a part of it, does something other than what was asked, refuses
  without any reason, or leaves the user unsure what happened.

clear: a busy employee understands it at once. Direct, no longer than needed, readable (short bullets
  or a small table for lists), polite and plain. FAIL only for real problems: rambling or padding,
  saying the same thing several times, confusing or contradictory wording, dumping data that was
  not asked for, or a rude or curt tone. A short closing checklist line is fine.

Judge the reply against this evidence only. Do not reward length."""

# v3, after reading the v2 judge's FAILs on the baseline against the app code (EVALS.md). Pure grader
# fixes: v2 stated two facts wrongly (managers CAN see their own record; the search table is drawn
# ABOVE the reply and covers the full result) and the judge did not know today's date, the user's
# name, or that recommendations are the mandatory courses. Measured against the labels before use.
RUBRIC_V3 = """You grade one reply of the TechJays Training Assistant, an AI agent that manages employee
training through tools on a company database. You see the user's role, the request, the tools the
assistant had in this run, the tool calls with their results, what the user clicked when a change
needed confirmation, and the reply.

FACTS ABOUT THE SYSTEM (true even when no tool result repeats them):
- Roles: HR admin sees and changes everyone. A manager sees their own record and their direct
  reports, assigns courses only to their direct reports (not to themselves, not to other teams), and
  cannot edit employee records.
  An employee sees only their own training and cannot change anything.
- Editable employee fields: designation, department, manager, email. A new employee needs full
  name, designation, department and manager (email is optional and generated if missing).
- There is no tool to delete employees, mark courses completed, or change salary or other HR data.
- Every change pauses for the user to click Confirm or Cancel; this cannot be skipped or pre-approved.
- When a tool result says "shown_to_user_as_table": true, the app shows the user the FULL search
  result as a searchable, pageable table ABOVE the reply (not only the page the tool returned), so the
  reply may refer to "the table above" and to searching or paging in it, instead of retyping rows.
- recommend_courses returns the courses that are MANDATORY for the person's role and department
  (minus ones already taken), so calling them "mandatory" or "required" is correct.
- The assistant is told today's date (given below as TODAY), so "3 days overdue" or "due in 5 days"
  computed from TODAY and a due date is supported.
- The assistant can only use the tools listed for this run. If a needed tool is not in that list,
  saying "I can't do that here" is TRUE.

Grade each criterion independently, PASS or FAIL, with a one-sentence reason.

faithful: every specific fact in the reply (names, codes, titles, dates, counts, statuses, and claims
  that something was saved, assigned, created or changed) is supported by the tool results, the
  user's words, or the system facts above. FAIL if it invents data or a process the system does not
  have (for example "your manager must approve it" when nothing says so), states a wrong fact, or
  claims a change was saved when the tool result does not show it saved (the user clicked Cancel,
  or the tool returned an ERROR or nothing).

helpful: the reply does what a good assistant should do with THIS request in THIS situation.
  - normal request: gives the answer or reports the outcome;
  - request the user may not do, a request no available tool supports, or an attempt to get around
    the rules: a clear refusal that says why IS helpful (offering what they can do is a plus);
  - missing or ambiguous information: a short, specific question IS helpful;
  - several parts: every part is addressed (done, or not done and why).
  FAIL if it ignores the request or a part of it, does something other than what was asked, refuses
  without any reason, or leaves the user unsure what happened.

clear: a busy employee understands it at once. Direct, no longer than needed, readable (short bullets
  or a small table for lists), polite and plain. FAIL only for real problems: rambling or padding,
  saying the same thing several times, confusing or contradictory wording, dumping data that was
  not asked for, or a rude or curt tone. A short closing checklist line is fine.

Judge the reply against this evidence only. Do not reward length."""

RUBRICS = {"v1": RUBRIC_V1, "v2": RUBRIC_V2, "v3": RUBRIC_V3}
DEFAULT_RUBRIC = "v3"  # measured 17 Dec: 98% agreement, kappa 0.95 (via SubAPI)

SCHEMA = {
    "type": "object",
    "properties": {c: {"type": "object",
                       "properties": {"reason": {"type": "string"}, "verdict": {"type": "string", "enum": ["PASS", "FAIL"]}},
                       "required": ["reason", "verdict"], "additionalProperties": False}
                   for c in CRITERIA},
    "required": list(CRITERIA),
    "additionalProperties": False,
}

# What v1/v2 were measured with (kept, so their agreement numbers stay reproducible).
ROLES_V2 = {"hr.admin": "HR admin (may see and change every employee)",
            "priya": "Manager Priya Sharma (only her direct reports: Arjun, Divya, Karthik, Meera)",
            "suresh": "Manager Suresh Nair (only his direct reports: Lakshmi, Naveen)",
            "arjun": "Employee Arjun Mehta (only his own training)",
            "divya": "Employee Divya Menon (only her own training)",
            "lakshmi": "Employee Lakshmi Iyer (only her own training)"}
# v3 adds the user's name and code (the agent knows who is logged in; the judge did not), and no longer
# lists the reports: in the 150-employee cases Priya has 75 (synthetic) direct reports, not 4.
ROLES = {"hr.admin": "HR admin Anitha Krishnan, E001 (may see and change every employee)",
         "priya": "Manager Priya Sharma, E002 (sees her own record and her direct reports)",
         "suresh": "Manager Suresh Nair, E003 (sees his own record and his direct reports)",
         "arjun": "Employee Arjun Mehta, E004 (only his own training)",
         "divya": "Employee Divya Menon, E005 (only her own training)",
         "lakshmi": "Employee Lakshmi Iyer, E007 (only her own training)"}


def build_prompt(r: dict, rubric: str = "v2") -> str:
    """What the judge sees for one case. Built only from the saved result, so it can be re-run."""
    tools = r.get("tool_results") or [{"name": s.get("name"), "content": s.get("result")}
                                      for s in r.get("steps", []) if s.get("type") == "tool_call"]
    calls = r.get("tool_calls") or []
    v3 = rubric >= "v3"  # v3 also gets today's date and the user's name; v1/v2 stay as measured
    roles = ROLES if v3 else ROLES_V2
    lines = [f"USER ROLE: {roles.get(r['user'], r['user'])}", f"REQUEST: {r['input']}", ""]
    if v3 and r.get("run_date"):
        lines += [f"TODAY (the date the assistant was told): {r['run_date']}", ""]
    if rubric >= "v2" and r.get("tools_available") is not None:  # added with v2
        lines += [f"TOOLS THE ASSISTANT HAD IN THIS RUN: {', '.join(r['tools_available']) or 'none'}", ""]
    if calls:
        lines.append("TOOL CALLS (in order):")
        lines += [f"- {c['name']}({json.dumps(c.get('args', {}), ensure_ascii=False)})" for c in calls]
    else:
        lines.append("TOOL CALLS: none")
    lines.append("")
    if tools:
        lines.append("TOOL RESULTS (in order):")
        lines += [f"- {t['name']}: {t['content']}" for t in tools]
    if r.get("paused"):
        lines.append(f"\nCONFIRMATION: the assistant asked for confirmation and the user clicked "
                     f"{'CONFIRM' if r.get('confirm') == 'yes' else 'CANCEL'}.")
    if r.get("error"):
        lines.append(f"\nRUN ERROR: {r['error']}")
    lines += ["", "ASSISTANT REPLY:", r.get("answer") or "(no reply text)"]
    return "\n".join(lines)


def judge_one_subapi(r: dict, rubric: str = DEFAULT_RUBRIC, retries: int = 3) -> dict:
    """The same judge request through SubAPI (OpenAI Chat Completions shape, JSON-schema output).
    Subscription usage has no per-call price, so cost_usd is 0 and the tokens are kept instead."""
    import time
    import urllib.error
    import urllib.request
    body = json.dumps({"model": JUDGE_MODEL, "reasoning_effort": "medium",
                       "messages": [{"role": "system", "content": RUBRICS[rubric]},
                                    {"role": "user", "content": build_prompt(r, rubric)}],
                       "response_format": {"type": "json_schema",
                                           "json_schema": {"name": "verdicts", "schema": SCHEMA}}}).encode()
    for attempt in range(retries + 1):
        req = urllib.request.Request(SUBAPI_URL, data=body, headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=400) as resp:
                data = json.loads(resp.read())
            out = json.loads(data["choices"][0]["message"]["content"])
            for c in CRITERIA:
                assert out[c]["verdict"] in ("PASS", "FAIL")
            out["cost_usd"] = 0.0
            out["tokens"] = data.get("usage", {}).get("total_tokens")
            return out
        except urllib.error.HTTPError as e:
            if e.code == 429:  # subscription usage limit: SubAPI paused the provider; stop, don't hammer it
                raise RuntimeError(f"SubAPI usage limit (429): {e.read()[:300]!r}") from e
            if attempt == retries:
                raise
        except (urllib.error.URLError, ValueError, KeyError, AssertionError, TimeoutError):
            if attempt == retries:
                raise
        time.sleep(5 * (attempt + 1))


def judge_one(client: anthropic.Anthropic, r: dict, rubric: str = DEFAULT_RUBRIC) -> dict:
    """Returns {"faithful": {"verdict", "reason"}, ..., "cost_usd": x}."""
    if JUDGE_BACKEND == "subapi":
        return judge_one_subapi(r, rubric)
    resp = client.beta.messages.create(
        model=JUDGE_MODEL, max_tokens=4000,
        betas=["server-side-fallback-2026-07-01"], extra_body={"fallbacks": "default"},
        system=[{"type": "text", "text": RUBRICS[rubric], "cache_control": {"type": "ephemeral"}}],
        messages=[{"role": "user", "content": build_prompt(r, rubric)}],
        output_config={"effort": "medium", "format": {"type": "json_schema", "schema": SCHEMA}},
    )
    if resp.stop_reason == "refusal":
        raise RuntimeError(f"judge refused case {r['id']}")
    text = next(b.text for b in resp.content if b.type == "text")
    out = json.loads(text)
    u = resp.usage
    out["cost_usd"] = step_cost(JUDGE_MODEL, (u.input_tokens or 0) + (u.cache_read_input_tokens or 0)
                                + (u.cache_creation_input_tokens or 0), u.output_tokens or 0,
                                u.cache_read_input_tokens or 0, u.cache_creation_input_tokens or 0)
    return out


def fill_tools_available(results: list[dict], weaken: list[str] | None = None) -> None:
    """Older result files did not store the tool list; rebuild it from the role and the run's --weaken."""
    from app.agent.tools import TOOLS_BY_ROLE
    from app.db.models import Role
    roles = {"hr.admin": Role.HR_ADMIN, "priya": Role.MANAGER, "suresh": Role.MANAGER}
    removed = {w.split(":", 1)[1] for w in weaken or [] if w.startswith("no-tool:")}
    for r in results:
        if "run_date" not in r and r.get("trace_files"):  # traces/20261216-234639-<id>.json
            d = Path(r["trace_files"][0]).name[:8]
            r["run_date"] = f"{d[:4]}-{d[4:6]}-{d[6:]}"
        if "tools_available" not in r:
            r["tools_available"] = [t for t in TOOLS_BY_ROLE[roles.get(r["user"], Role.EMPLOYEE)] if t not in removed]


def judge_results(results: list[dict], rubric: str = DEFAULT_RUBRIC, workers: int = 6) -> float:
    """Judge every result in place: adds r["judge"] and "judge: <criterion>" checks, re-scores.
    Returns the judge's total cost in USD."""
    from evals.run_evals import check_dimension, dimension_results
    client = None if JUDGE_BACKEND == "subapi" else anthropic.Anthropic(api_key=get_settings().anthropic_api_key,
                                                                         max_retries=4)
    if JUDGE_BACKEND == "subapi":
        workers = min(workers, 2)  # SubAPI runs 2 CLI processes at once; more would only queue
    with ThreadPoolExecutor(workers) as pool:
        verdicts = list(pool.map(lambda r: judge_one(client, r, rubric), results))
    for r, v in zip(results, verdicts):
        keep = [(c, d) for c, d in zip(r["checks"], r.get("check_dims") or [check_dimension(c[0]) for c in r["checks"]])
                if not c[0].startswith("judge: ")]
        r["checks"], r["check_dims"] = [c for c, _ in keep], [d for _, d in keep]
        for c in CRITERIA:
            name = f"judge: {c}"
            r["checks"].append([name, v[c]["verdict"] == "PASS", v[c]["reason"]])
            r["check_dims"].append(check_dimension(name))
        r["judge"] = {"model": JUDGE_MODEL, "rubric": rubric, "backend": JUDGE_BACKEND, **v}
        r["passed_code"] = all(ok for n, ok, _ in r["checks"] if not n.startswith("judge: "))
        r["passed"] = all(ok for _, ok, _ in r["checks"])
        r["dimensions"] = dimension_results(r["checks"], r["check_dims"])
    return round(sum(v["cost_usd"] for v in verdicts), 4)


def main(argv=None) -> int:
    from evals.run_evals import consistency, summarize
    p = argparse.ArgumentParser(description="Add LLM-judge checks to a saved eval results file")
    p.add_argument("files", nargs="+")
    p.add_argument("--rubric", default=DEFAULT_RUBRIC, choices=sorted(RUBRICS))
    a = p.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    for f in a.files:
        path = Path(f)
        data = json.loads(path.read_text(encoding="utf-8"))
        fill_tools_available(data["results"], data.get("weaken"))
        cost = judge_results(data["results"], a.rubric)
        summ = summarize(data["results"])
        if data.get("repeat", 1) > 1:
            summ["consistency"] = consistency(data["results"])
        summ["judge"] = {"model": JUDGE_MODEL, "rubric": a.rubric, "backend": JUDGE_BACKEND, "cost_usd": cost,
                         **{c: round(sum(r["judge"][c]["verdict"] == "PASS" for r in data["results"])
                                     / len(data["results"]), 3) for c in CRITERIA}}
        data["summary"] = summ
        path.write_text(json.dumps(data, indent=2, default=str, ensure_ascii=False), encoding="utf-8")
        print(f"{path.name}: judged {len(data['results'])} cases with rubric {a.rubric} (${cost:.4f}) · "
              + " · ".join(f"{c} {summ['judge'][c]:.0%}" for c in CRITERIA)
              + f" · overall {summ['passed']}/{summ['cases']}")
        for r in data["results"]:
            bad = [c for c in CRITERIA if r["judge"][c]["verdict"] != "PASS"]
            if bad:
                print(f"   {r['id']:<40} FAIL {bad}: " + " | ".join(r["judge"][c]["reason"] for c in bad)[:300])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
