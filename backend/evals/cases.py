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
    EvalCase(
        event_id="EVAL-EVT-9",
        name="ambiguous_match_vs_proximity",
        description="AMBIGUOUS: a cross-region full-product-match SO vs a same-region partial-match SO. "
        "Scores are close by design (0.805 vs 0.76); product-match + performance edge out the proximity penalty, "
        "so the far-but-strong candidate ranks #1. The rationale should name the trade-off.",
        expected_shortlist_order=["EVAL-SO-9-STRONG-FAR", "EVAL-SO-9-NEAR-PARTIAL"],
        expected_decision="recommend",
        expected_assigned_so_id="EVAL-SO-9-STRONG-FAR",
    ),
    EvalCase(
        event_id="EVAL-EVT-10",
        name="overloaded_top_pick_loses",
        description="The higher-performing SO is overloaded (load 8); an available full-match SO must rank first "
        "because the workload penalty outweighs the performance edge.",
        expected_shortlist_order=["EVAL-SO-10-AVAIL", "EVAL-SO-10-OVERLOADED"],
        expected_decision="recommend",
        expected_assigned_so_id="EVAL-SO-10-AVAIL",
    ),
    EvalCase(
        event_id="EVAL-EVT-11",
        name="three_way_ranking",
        description="Three candidates differing only in performance — must produce a strict 3-way order, not just a top pick.",
        expected_shortlist_order=["EVAL-SO-11-TOP", "EVAL-SO-11-MID", "EVAL-SO-11-LOW"],
        expected_decision="recommend",
        expected_assigned_so_id="EVAL-SO-11-TOP",
    ),
    EvalCase(
        event_id="EVAL-EVT-12",
        name="recommend_at_threshold_boundary",
        description="decide() boundary: confidence 0.56 is just above the 0.55 hold threshold — must recommend.",
        expected_shortlist_order=["EVAL-SO-12-ONLY"],
        expected_decision="recommend",
        expected_assigned_so_id="EVAL-SO-12-ONLY",
        mock_confidence=0.56,
        always_mock=True,
    ),
    EvalCase(
        event_id="EVAL-EVT-13",
        name="hold_just_below_threshold",
        description="decide() boundary: confidence 0.54 is just below 0.55 — must hold, not force a recommendation.",
        expected_shortlist_order=["EVAL-SO-13-ONLY"],
        expected_decision="hold",
        expected_assigned_so_id=None,
        mock_confidence=0.54,
        always_mock=True,
    ),
    EvalCase(
        event_id="EVAL-EVT-14",
        name="ambiguous_load_outweighs_product",
        description="AMBIGUOUS: an overloaded (load 8) full-product-match SO vs an available partial-match SO. "
        "The steep workload penalty is decisive here — the available partial-match candidate wins despite the "
        "weaker product fit. Mirrors scenario 9 (which resolves the other way) to show the trade-off cuts both ways.",
        expected_shortlist_order=["EVAL-SO-14-AVAIL-PARTIAL", "EVAL-SO-14-OVER-FULL"],
        expected_decision="recommend",
        expected_assigned_so_id="EVAL-SO-14-AVAIL-PARTIAL",
    ),
]
