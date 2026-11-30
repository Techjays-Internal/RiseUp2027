"""Expected outcomes for each eval scenario in fixtures.py.

`expected_shortlist_order` is the full, exact candidate ordering the
deterministic shortlist.py scoring must produce — not just a top pick —
because several scenarios exist specifically to test relative ordering
(tie-break, load preference, performance preference).

`mock_confidence`, when set, is used (instead of a live OpenAI call) to test
the decide() hold-vs-recommend threshold routing in isolation from ranking
quality — see run_evals.py.
"""

from dataclasses import dataclass


@dataclass
class EvalCase:
    event_id: str
    name: str
    description: str
    expected_shortlist_order: list[str]
    expected_decision: str  # "recommend" | "hold"
    expected_assigned_so_id: str | None = None
    mock_confidence: float | None = None  # drives the decision-routing-only cases
    always_mock: bool = False  # True = never run live, even with --live (tests decide() itself, not ranking quality)


CASES = [
    EvalCase(
        event_id="EVAL-EVT-1",
        name="clear_winner",
        description="One candidate dominates every scoring dimension — must rank #1 regardless of LLM input.",
        expected_shortlist_order=["EVAL-SO-1-STRONG", "EVAL-SO-1-WEAK"],
        expected_decision="recommend",
        expected_assigned_so_id="EVAL-SO-1-STRONG",
    ),
    EvalCase(
        event_id="EVAL-EVT-2",
        name="tie_break_by_assessment",
        description="Two candidates with identical product-match/proximity/load/performance scores; only assessment score differs.",
        expected_shortlist_order=["EVAL-SO-2-A", "EVAL-SO-2-B"],
        expected_decision="recommend",
        expected_assigned_so_id="EVAL-SO-2-A",
    ),
    EvalCase(
        event_id="EVAL-EVT-3",
        name="cross_region_only_candidate",
        description="Exactly one eligible candidate, and they're in a different region (proximity penalty) — must still be shortlisted and recommended; no better alternative exists.",
        expected_shortlist_order=["EVAL-SO-3-ONLY"],
        expected_decision="recommend",
        expected_assigned_so_id="EVAL-SO-3-ONLY",
    ),
    EvalCase(
        event_id="EVAL-EVT-4",
        name="no_eligible_candidates",
        description="Territory needs a product nobody active is certified for — must hold without ever calling the LLM.",
        expected_shortlist_order=[],
        expected_decision="hold",
        expected_assigned_so_id=None,
    ),
    EvalCase(
        event_id="EVAL-EVT-5",
        name="load_preference",
        description="Two otherwise-identical candidates differ only in current workload — the less busy one must rank first.",
        expected_shortlist_order=["EVAL-SO-5-LOWLOAD", "EVAL-SO-5-HIGHLOAD"],
        expected_decision="recommend",
        expected_assigned_so_id="EVAL-SO-5-LOWLOAD",
    ),
    EvalCase(
        event_id="EVAL-EVT-6",
        name="performance_preference",
        description="Two otherwise-identical candidates differ only in 6-month performance rating — the stronger performer must rank first.",
        expected_shortlist_order=["EVAL-SO-6-HIGHPERF", "EVAL-SO-6-LOWPERF"],
        expected_decision="recommend",
        expected_assigned_so_id="EVAL-SO-6-HIGHPERF",
    ),
    EvalCase(
        event_id="EVAL-EVT-7",
        name="hold_on_low_confidence",
        description="Tests the decide() threshold itself: a low-confidence ranking must route to hold, not a forced recommendation.",
        expected_shortlist_order=["EVAL-SO-7-CAND"],
        expected_decision="hold",
        expected_assigned_so_id=None,
        mock_confidence=0.30,
        always_mock=True,
    ),
    EvalCase(
        event_id="EVAL-EVT-8",
        name="recommend_on_high_confidence",
        description="Tests the decide() threshold itself: a high-confidence ranking must route to recommend.",
        expected_shortlist_order=["EVAL-SO-8-ONLY"],
        expected_decision="recommend",
        expected_assigned_so_id="EVAL-SO-8-ONLY",
        mock_confidence=0.90,
    ),
]
