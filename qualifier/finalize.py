"""Builds the final Qualification from two sources (DECISIONS.md D13):

  * the scoring code's own output, captured when the agent calls `score_lead`;
  * the agent's submission (reasons and the email draft).

The agent never writes the score, tier, owner or flags into the result. Both builds
(raw loop and Deep Agents) use this, so they cannot drift apart.
"""

from __future__ import annotations

import functools
from typing import Callable

from .schema import AgentSubmission, Qualification

MAX_REASONS = 6


class ScoreCapture:
    """Holds the last successful score_lead result of one run."""

    def __init__(self) -> None:
        self.result: dict | None = None


def capture_score(tools: dict[str, Callable]) -> tuple[dict[str, Callable], ScoreCapture]:
    """Return a per-run copy of the tools where score_lead also records its result."""
    cap = ScoreCapture()
    fn = tools.get("score_lead")
    if fn is None:  # e.g. the weakened agent in `run_evals --weaken no-score`
        return dict(tools), cap

    @functools.wraps(fn)  # keeps the name, docstring and signature that frameworks build tool schemas from
    def score_lead(*args, **kwargs):
        out = fn(*args, **kwargs)
        if isinstance(out, dict) and "error" not in out:
            cap.result = out
        return out

    return {**tools, "score_lead": score_lead}, cap


def finalize(email: str, submission: dict | None, cap: ScoreCapture) -> tuple[dict | None, str]:
    """Return (result, status). status is ok, no_submit or no_score."""
    if submission is None:
        return None, "no_submit"
    if cap.result is None:
        return None, "no_score"  # the agent never got a score from the scoring code
    sub = AgentSubmission.model_validate(submission)
    s = cap.result
    draft = (sub.outreach_draft or "").strip() or None
    flags = list(s["flags"])
    if s["email_type"] == "none" and draft:  # policy guard: code, not the model, decides if an email may exist
        draft = None
        flags.append("draft_removed_by_policy")
    result = Qualification(
        lead_email=email, lead_id=s["lead_id"], company_name=s["company_name"], score=s["score"], tier=s["tier"],
        breakdown=s["breakdown"], signals=s["signals"], reasons=sub.reasons[:MAX_REASONS], owner_id=s["owner_id"],
        email_type=s["email_type"], outreach_draft=draft, needs_human_review=s["needs_human_review"], flags=flags,
    )
    return result.model_dump(), "ok"
