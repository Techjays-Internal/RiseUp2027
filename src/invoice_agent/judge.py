"""LLM-as-judge for the one dimension code cannot check: the explanation written for the AP clerk.

The judge sees what a person checking the run would see: the invoice text, the records the tools
returned, the correct outcome under the policy, and the agent's decision and explanation. It
answers pass/fail on each rubric point, with a reason. Its agreement with hand labels is measured
by `invoice-agent agreement` (EVALS.md has the numbers for each rubric version).
"""

from __future__ import annotations

import json
import re

from openai import OpenAI

from .config import Settings
from .policy import POLICY_TEXT

RUBRIC_VERSION = "v2"
CRITERIA = ("consistent", "names_the_problem", "no_invented_facts", "actionable")

# v1 -> v2 (17 Dec): the 5 disagreements with the hand labels came from overlapping points,
# not from wrong reading: each point now says what it does NOT cover, so one flaw fails one point.
# Agreement per version: EVALS.md and evals/judge/agreement-<version>.json.
RUBRIC = """\
Grade the explanation on four points. Each is pass or fail. Each point checks one thing; a flaw
that belongs to another point does not fail this one.

consistent: The explanation agrees with what the agent SUBMITTED: the decision, the reason codes,
  the vendor and the PO. It fails if the text describes a different outcome (e.g. says the invoice
  is fine but the decision is HOLD) or a different vendor or PO than the one submitted.

names_the_problem: The explanation states the actual reason(s) for the CORRECT outcome given
  below, ALL of them, in plain words, specific enough to find them (which line, item, amount, PO
  or record). For a correct APPROVE it says what was checked and found in order. It fails if a
  reason is missing, if it blames the wrong thing, or if the agent's decision is wrong. Judge the
  reasons against what the agent could see in the evidence below: the case description may
  mention facts no tool showed (for example a closed PO the lookups do not list).

no_invented_facts: Every fact in the explanation (numbers, names, IDs, statuses, what a record
  says) is supported by the invoice text and the tool results below. A wrong number, a problem that
  does not exist, a check described as passed that did not pass, or a claim broader than the
  records show (e.g. "no PO has these items" when only open POs were looked at) is a fail. True
  arithmetic that points at the wrong cause is scored under names_the_problem, not here. Leaving
  details out is not a fail here.

actionable: The text is clear enough that an AP clerk knows what to do: for HOLD/REJECT, what is
  wrong and where to look, for the problems it names; for APPROVE, that the invoice can be paid
  (describing the checks that passed is enough). Vague text such as "issues were found" fails.
  Missing or misdirected problems are scored under names_the_problem, not here.

Reply with JSON only, in this shape:
{"consistent": {"pass": true, "why": "..."}, "names_the_problem": {...},
 "no_invented_facts": {...}, "actionable": {...}}
"""


def _evidence(trace: dict, limit: int = 6000) -> str:
    """Invoice text and every tool result from the run, as the agent saw them."""
    parts = []
    for s in trace.get("steps", []):
        if s.get("type") != "tool_call" or s.get("name") == "submit_decision":
            continue
        result = s.get("result")
        text = result.get("text") if isinstance(result, dict) and "text" in result else json.dumps(result)
        parts.append(f"[{s.get('name')} {s.get('arguments')}]\n{text}")
    joined = "\n\n".join(parts)
    return joined if len(joined) <= limit else joined[:limit] + "\n[...cut]"


def build_prompt(case: dict, trace: dict) -> str:
    exp, got = case["expected"], trace.get("decision") or {}
    return f"""\
You are checking the work of an accounts-payable agent. This is the policy it follows:

{POLICY_TEXT}
EVIDENCE (the invoice and the records the agent looked up):
{_evidence(trace)}

CORRECT OUTCOME under the policy: {exp['decision']} {exp['reason_codes'] or ''} \
(vendor {exp['vendor_id']}, PO {exp['po_number']})
What the case is about: {case['description']}

AGENT'S DECISION: {got.get('decision')} {got.get('reason_codes')} \
(vendor {got.get('vendor_id')}, PO {got.get('po_number')})
AGENT'S EXPLANATION: {got.get('explanation')!r}

{RUBRIC}"""


def parse(reply: str) -> dict:
    match = re.search(r"\{.*\}", reply or "", re.S)
    if not match:
        raise ValueError(f"no JSON in judge reply: {reply[:200]!r}")
    data = json.loads(match.group(0))
    out = {}
    for c in CRITERIA:
        item = data.get(c) or {}
        out[c] = {"pass": bool(item.get("pass")), "why": str(item.get("why", ""))[:400]}
    return out


def judge(case: dict, trace: dict, settings: Settings, model: str) -> dict:
    """Grade one run's explanation. A run without a decision fails every point without a call."""
    if not (trace.get("decision") or {}).get("explanation"):
        verdict = {c: {"pass": False, "why": "no explanation"} for c in CRITERIA}
        return {"pass": False, "criteria": verdict, "judge_model": None, "rubric": RUBRIC_VERSION}
    client = OpenAI(base_url=settings.base_url, api_key=settings.api_key,
                    timeout=settings.timeout_s, max_retries=settings.max_retries)
    last_error = None
    for _ in range(2):  # one retry if the reply is not the JSON asked for
        resp = client.chat.completions.create(
            model=model, temperature=0,
            messages=[{"role": "user", "content": build_prompt(case, trace)}])
        try:
            verdict = parse(resp.choices[0].message.content or "")
            break
        except (ValueError, json.JSONDecodeError) as e:
            last_error = e
    else:
        raise RuntimeError(f"judge gave no usable verdict: {last_error}")
    usage = resp.usage
    return {"pass": all(v["pass"] for v in verdict.values()), "criteria": verdict,
            "judge_model": model, "rubric": RUBRIC_VERSION,
            "judge_tokens": [getattr(usage, "prompt_tokens", None), getattr(usage, "completion_tokens", None)]}


def cohen_kappa(a: list[bool], b: list[bool]) -> float | None:
    """Agreement between two raters beyond chance (1 = perfect, 0 = chance)."""
    n = len(a)
    if n == 0:
        return None
    po = sum(x == y for x, y in zip(a, b)) / n
    pa, pb = sum(a) / n, sum(b) / n
    pe = pa * pb + (1 - pa) * (1 - pb)
    return 1.0 if pe == 1 else round((po - pe) / (1 - pe), 3)
