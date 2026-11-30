"""Bounded LLM calls for the DevOps agent — explain a finding, or draft fix
content for checks with no safe mechanical patch. Same resilience pattern as
the Coverage Agent: one bounded call, fall back to deterministic text (the
check's own `recommendation`) if the call fails for any reason.
"""

import os

from openai import OpenAI

MODEL = os.environ.get("OPENAI_MODEL", "gpt-4o-mini")


def _client() -> OpenAI:
    return OpenAI(api_key=os.environ.get("OPENAI_API_KEY", ""))


def explain_check(check) -> str:
    try:
        completion = _client().chat.completions.create(
            model=MODEL,
            messages=[
                {
                    "role": "system",
                    "content": "You explain a single DevOps finding for a small bootcamp "
                    "project, in 2-3 sentences, plain language, grounded only in the "
                    "evidence given — no generic advice.",
                },
                {
                    "role": "user",
                    "content": f"Finding: {check.label} — {check.status}\n"
                    f"Evidence: {check.evidence}\n"
                    f"Default recommendation: {check.recommendation}\n"
                    "Explain why this matters for this specific project, briefly.",
                },
            ],
        )
        return completion.choices[0].message.content or check.recommendation
    except Exception:
        return f"(offline) {check.recommendation}"


def draft_fix(check) -> str:
    try:
        completion = _client().chat.completions.create(
            model=MODEL,
            messages=[
                {
                    "role": "system",
                    "content": "You draft a concrete, minimal fix for one DevOps finding in "
                    "a small bootcamp project. Respond with plain text: a short explanation "
                    "then, if applicable, a fenced code block with the exact file content or "
                    "diff to apply. Don't over-engineer — the smallest fix that closes the gap.",
                },
                {
                    "role": "user",
                    "content": f"Finding: {check.label} — {check.status}\n"
                    f"Evidence: {check.evidence}\n"
                    f"Default recommendation: {check.recommendation}\n"
                    "Draft the fix.",
                },
            ],
        )
        return completion.choices[0].message.content or check.recommendation
    except Exception:
        return f"(offline — showing default guidance, not an LLM draft)\n{check.recommendation}"
