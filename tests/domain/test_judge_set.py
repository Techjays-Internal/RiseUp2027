from datetime import date

from standup_copilot.domain.rules.agreement import agreement
from standup_copilot.domain.usecases.build_judge_set import (
    ExtractionSource, ResearchSource, build_judge_set)

T = "Ana: I'll finish the export by Friday.\nBen: I'm blocked on the VPN.\nCy: ok"


def ext(n):
    return ExtractionSource(f"c{n}", date(2026, 12, 1), T, [
        {"type": "action", "summary": "Finish the export", "owner": "Ana",
         "due_date": "2026-12-04", "source_quote": "finish the export by Friday"},
        {"type": "blocker", "summary": "Blocked on VPN", "owner": "Ben", "due_date": None,
         "source_quote": "blocked on the VPN"}])


def test_set_has_the_right_size_share_and_a_blind_order():
    research = [ResearchSource("r1", [{"claim": "The launch moved", "citations": [
        {"quote": "launch moves to Dec 15"}]}])]
    items, key = build_judge_set([ext(n) for n in range(10)], research, size=20)
    assert len(items) == 20 and [i.id for i in items] == [f"j{n:02d}" for n in range(1, 21)]
    corrupted = [k for k in key if k.corruption]
    assert len(corrupted) == 7  # 35% of 20
    assert {k.corruption for k in corrupted} <= {"owner", "date", "added_fact"}
    # corrupted items are spread out, not all at the top of the sheet
    assert {k.item_id for k in corrupted} != {f"j{n:02d}" for n in range(1, 8)}
    ev = next(i for i in items if "Finish the export" in i.claim).evidence
    assert ev.startswith("(meeting date 2026-12-01)") and "Ana: I'll finish" in ev


def test_same_seed_same_set():
    a = build_judge_set([ext(n) for n in range(5)], [], size=8)
    b = build_judge_set([ext(n) for n in range(5)], [], size=8)
    assert a == b


def test_kappa_perfect_chance_and_undefined():
    perfect = agreement([("supported", "supported"), ("unsupported", "unsupported")] * 5)
    assert perfect.accuracy == 1.0 and perfect.kappa == 1.0
    lenient = agreement([("supported", "supported")] * 6 + [("unsupported", "supported")] * 4)
    assert lenient.accuracy == 0.6 and lenient.kappa == 0.0  # no better than chance
    assert lenient.judge_supported_human_not == 4
    assert agreement([("supported", "supported")] * 3).kappa is None
