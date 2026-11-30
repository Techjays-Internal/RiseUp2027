"""Variant B: thin custom loop, no agent framework at all.

Same task as the LangGraph Coverage Agent — rank candidates, retry on bad
output, decide hold vs. recommend — expressed as a single Python function
with a plain `for` loop and `try`/`except`, instead of a graph. This is the
baseline every "do we need a framework at all" question should be checked
against.
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.coverage.llm import SYSTEM_PROMPT, build_user_prompt, validate_ranking
from app.coverage.shortlist import build_shortlist

MAX_RETRIES = 2
HOLD_CONFIDENCE_THRESHOLD = 0.55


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

    # The entire "framework" here is this flat loop: try, catch, retry, give up.
    for attempt in range(MAX_RETRIES + 1):
        try:
            raw = mock_fn(messages)
            parsed = json.loads(raw)
            ranking = validate_ranking(parsed, candidate_ids)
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
            {
                "so_id": c.so_id,
                "rank": i + 1,
                "confidence": round(min(max(c.core_score, 0.0), 1.0), 2),
                "rationale": f"Deterministic fallback: core_score {c.core_score:.2f}.",
            }
            for i, c in enumerate(candidates)
        ]

    top = ranking[0]
    confidence = float(top["confidence"])
    if confidence >= HOLD_CONFIDENCE_THRESHOLD:
        decision, assigned, hold_reason = "recommend", top["so_id"], None
    else:
        decision, assigned, hold_reason = (
            "hold",
            None,
            f"Top candidate confidence {confidence:.2f} is below the "
            f"{HOLD_CONFIDENCE_THRESHOLD:.2f} hold threshold — parked for manager review.",
        )

    return {
        "decision": decision,
        "assigned_so_id": assigned,
        "confidence": confidence,
        "rationale": top["rationale"],
        "hold_reason": hold_reason,
        "used_fallback_ranking": used_fallback,
        "retries_used": retries_used,
    }
