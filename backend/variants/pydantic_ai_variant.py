"""Variant C: PydanticAI.

Same task again. PydanticAI's pitch is that output-shape validation is
declarative (Field constraints on a model) instead of hand-written — see
`RankingEntry` below vs. `app/coverage/llm.py::validate_ranking()`'s ~25
lines of manual `if`/`raise`. Cross-candidate consistency (every so_id
covered exactly once, ranks 1..N with no gaps) is still a plain business
rule neither framework's schema layer expresses for you — written once here,
identically to the other two variants.

Needs the isolated venv: backend/variants/.venv (NOT backend/.venv — see
backend/variants/README.md for why).
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pydantic import BaseModel, Field, field_validator

from app.coverage.llm import SYSTEM_PROMPT, build_user_prompt
from app.coverage.shortlist import build_shortlist

MAX_RETRIES = 2
HOLD_CONFIDENCE_THRESHOLD = 0.55


class RankingEntry(BaseModel):
    so_id: str
    rank: int = Field(ge=1)
    confidence: float = Field(ge=0, le=1)
    rationale: str


class RankingOutput(BaseModel):
    ranking: list[RankingEntry]

    @field_validator("ranking")
    @classmethod
    def _non_empty(cls, v):
        if not v:
            raise ValueError("ranking must not be empty")
        return v


def _check_covers_candidates(ranking: list[RankingEntry], candidate_ids: set[str]) -> None:
    # Cross-candidate consistency — a business rule, not a schema concern;
    # PydanticAI doesn't express this any more tersely than plain Python does.
    seen_ids = {r.so_id for r in ranking}
    seen_ranks = {r.rank for r in ranking}
    if seen_ids != candidate_ids:
        raise ValueError("ranking does not cover every shortlisted candidate exactly once")
    if seen_ranks != set(range(1, len(candidate_ids) + 1)):
        raise ValueError(f"rank values must be exactly 1..{len(candidate_ids)} with no gaps/repeats")


def run(conn, event_id: str, mock_fn) -> dict:
    event, territory, candidates = build_shortlist(conn, event_id)

    if not candidates:
        return {
            "decision": "hold",
            "assigned_so_id": None,
            "confidence": None,
            "rationale": "No certified candidate available for this territory's product mix.",
            "hold_reason": "no_eligible_candidates",
            "used_fallback_ranking": False,
            "retries_used": 0,
        }

    candidate_ids = {c.so_id for c in candidates}
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": build_user_prompt(event, territory, candidates)},
    ]

    ranking = None
    used_fallback = False
    retries_used = 0

    # Test/mock mode (mock_fn given): bypass the live pydantic_ai.Agent and
    # validate through the same RankingOutput model directly, so the
    # comparison measures PydanticAI's validation ergonomics, not network
    # access this sandbox blocks anyway (see README). In production (no
    # mock_fn), swap this block for:
    #   from pydantic_ai import Agent
    #   agent = Agent(f"openai:{MODEL}", output_type=RankingOutput,
    #                  system_prompt=SYSTEM_PROMPT, retries=MAX_RETRIES)
    #   result = agent.run_sync(build_user_prompt(...))
    #   ranking = result.output.ranking
    # — PydanticAI's `retries=` retries automatically inside run_sync; the
    # manual loop below exists only because bypassing Agent for the mock
    # also bypasses that built-in retry.
    for attempt in range(MAX_RETRIES + 1):
        try:
            raw = mock_fn(messages)
            parsed = RankingOutput.model_validate(json.loads(raw))
            _check_covers_candidates(parsed.ranking, candidate_ids)
            ranking = sorted(parsed.ranking, key=lambda r: r.rank)
            break
        except Exception as exc:
            retries_used = attempt + 1
            messages.append(
                {
                    "role": "user",
                    "content": f"Your previous response was invalid: {exc}. "
                    "Reply again with ONLY the corrected JSON object, same shape.",
                }
            )

    if ranking is None:
        used_fallback = True
        ranking = [
            RankingEntry(
                so_id=c.so_id,
                rank=i + 1,
                confidence=round(min(max(c.core_score, 0.0), 1.0), 2),
                rationale=f"Deterministic fallback: core_score {c.core_score:.2f}.",
            )
            for i, c in enumerate(candidates)
        ]

    top = ranking[0]
    if top.confidence >= HOLD_CONFIDENCE_THRESHOLD:
        decision, assigned, hold_reason = "recommend", top.so_id, None
    else:
        decision, assigned, hold_reason = (
            "hold",
            None,
            f"Top candidate confidence {top.confidence:.2f} is below the "
            f"{HOLD_CONFIDENCE_THRESHOLD:.2f} hold threshold — parked for manager review.",
        )

    return {
        "decision": decision,
        "assigned_so_id": assigned,
        "confidence": top.confidence,
        "rationale": top.rationale,
        "hold_reason": hold_reason,
        "used_fallback_ranking": used_fallback,
        "retries_used": retries_used,
    }
