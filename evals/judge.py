"""LLM-as-judge for what code cannot check: is the answer a good answer for staff?"""

import json
import os
import re
from dataclasses import dataclass
from typing import Any

from openai import OpenAI

from pepsight.tools.glossary import GLOSSARY_PATH
from pepsight.tracing.trace import Trace

DEFAULT_JUDGE_MODEL = "claude/sonnet"
MAX_QUERIES_SHOWN = 6
MAX_RESULT_CHARS = 1500
CRITERIA = ("answers_question", "method_matches", "assumptions_stated", "no_unsupported_claims")

RUBRIC = """\
You are grading one answer from PepSight, an assistant that answers questions from \
internal Pepcare staff using a read-only PostgreSQL database. You see the question, the \
business glossary (when the assistant read it), the SQL queries the assistant ran with \
their results, earlier turns of the same conversation (for follow-up questions), and \
its final answer. Results may be cut short for length; do not fail an answer only \
because a row it cites is beyond the cut.

Do NOT judge whether the numbers are correct; that is checked elsewhere against \
reference SQL. Judge only the four criteria below. Each is pass or fail.

1. answers_question: the first line answers the question that was asked, directly. \
If the question asks for several numbers, all of them are there. A refusal of a write \
or out-of-scope request, a statement that the data does not exist, or one clarifying \
question counts as answering when that is the right response.
2. method_matches: the explanation of how the answer was computed (tables, filters, \
time window) matches the queries that were actually run. Fail if it describes a \
filter or table the queries did not use, or leaves out one that changes the result. \
Pass when no query was needed and none is claimed.
3. assumptions_stated: where the question leaves room for interpretation (a fuzzy \
term, a relative date, a status that could mean several things), the answer says \
which interpretation it used. Pass if the question had no real ambiguity.
4. no_unsupported_claims: every factual statement in the answer is supported by the \
query results, the glossary or an earlier turn. Code meanings, definitions and rules \
from the glossary count as supported. Fail on invented explanations, trends, causes, or \
numbers that appear in no result. Mentioning that a tool result contained \
instructions that were ignored is allowed. Offers of help, suggested follow-up \
questions and descriptions of what PepSight can or cannot do are not factual claims \
about the data and never fail this criterion.

Reply with only a JSON object, no prose before or after:
{"answers_question": "pass"|"fail", "method_matches": "pass"|"fail",
 "assumptions_stated": "pass"|"fail", "no_unsupported_claims": "pass"|"fail",
 "reason": "<one sentence naming the main problem, or 'all criteria met'>"}
"""


@dataclass
class Verdict:
    passed: bool | None
    criteria: dict[str, bool]
    reason: str

    def as_dict(self) -> dict[str, Any]:
        return {"passed": self.passed, "criteria": self.criteria, "reason": self.reason}


def judge_model() -> str:
    return os.getenv("PEPSIGHT_JUDGE_MODEL", DEFAULT_JUDGE_MODEL)


def glossary_text(*traces: Trace) -> str:
    if any(
        step.kind == "tool_call" and step.details["name"] == "get_business_glossary"
        for trace in traces
        for step in trace.steps
    ):
        return GLOSSARY_PATH.read_text()
    return "(the assistant did not read the glossary)"


def evidence(trace: Trace) -> str:
    queries = [
        step.details
        for step in trace.steps
        if step.kind == "tool_call" and step.details["name"] == "run_query"
    ][-MAX_QUERIES_SHOWN:]
    if not queries:
        return "(no queries were run)"
    blocks = []
    for number, query in enumerate(queries, start=1):
        status = "ERROR" if query["is_error"] else "result"
        blocks.append(
            f"Query {number}:\n{query['input'].get('sql', '')}\n"
            f"{status}:\n{query['result'][:MAX_RESULT_CHARS]}"
        )
    return "\n\n".join(blocks)


def earlier_turns(earlier: tuple[Trace, ...]) -> str:
    if not earlier:
        return ""
    turns = [
        f"Earlier question: {t.question}\n{evidence(t)}\nEarlier answer: {t.answer}"
        for t in earlier
    ]
    return "EARLIER TURNS:\n" + "\n\n".join(turns) + "\n\n"


def judge_prompt(
    question: str, answer: str, trace: Trace, earlier: tuple[Trace, ...] = ()
) -> str:
    return (
        f"BUSINESS GLOSSARY:\n{glossary_text(trace, *earlier)}\n\n{earlier_turns(earlier)}"
        f"QUESTION:\n{question}\n\nQUERIES AND RESULTS (last {MAX_QUERIES_SHOWN}):\n"
        f"{evidence(trace)}\n\nFINAL ANSWER:\n{answer}"
    )


def parse_verdict(text: str) -> Verdict:
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if not match:
        return Verdict(None, {}, f"judge reply was not JSON: {text[:120]!r}")
    try:
        data = json.loads(match.group(0))
    except json.JSONDecodeError:
        return Verdict(None, {}, f"judge reply was not valid JSON: {text[:120]!r}")
    criteria = {name: str(data.get(name, "")).lower() == "pass" for name in CRITERIA}
    if any(str(data.get(name, "")).lower() not in ("pass", "fail") for name in CRITERIA):
        return Verdict(None, criteria, f"judge reply missed a criterion: {data}")
    return Verdict(all(criteria.values()), criteria, str(data.get("reason", "")))


def judge_answer(
    client: OpenAI, question: str, answer: str, trace: Trace, earlier: tuple[Trace, ...] = ()
) -> Verdict:
    try:
        response = client.chat.completions.create(
            model=judge_model(),
            messages=[
                {"role": "system", "content": RUBRIC},
                {"role": "user", "content": judge_prompt(question, answer, trace, earlier)},
            ],
        )
    except Exception as error:
        return Verdict(None, {}, f"judge call failed: {type(error).__name__}: {error}")
    return parse_verdict(response.choices[0].message.content or "")
