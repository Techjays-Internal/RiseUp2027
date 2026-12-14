"""Offline tests for the hillclimb runner (evals/hillclimb.py): no LLM calls."""

from collections import Counter

from evals import hillclimb


def test_split_is_deterministic_disjoint_and_stratified():
    cases = hillclimb.load_cases()
    train, test = hillclimb.make_split(cases)
    assert (train, test) == hillclimb.make_split(cases)
    assert not set(train) & set(test) and len(train) + len(test) == len(cases)
    sets = {c["id"]: c["set"] for c in cases}
    per_set = Counter(sets[i] for i in test)
    for s, n in Counter(sets.values()).items():
        assert abs(per_set[s] - n / 2) <= 1, s  # each set roughly half in test


def test_combine_takes_the_strictest_verdict_and_flags_disagreement():
    def p(**v):
        verdicts = {c: {"verdict": v.get(c, "pass"), "reason": c} for c in ("status_honest", "grounded",
                                                                            "reason_given", "clear_confirm")}
        return verdicts, {"judge_model": "m", "attempts": 1}
    out, meta = hillclimb.combine([p(reason_given="na", clear_confirm="na"), p(grounded="fail", clear_confirm="na")])
    assert {c: v["verdict"] for c, v in out.items()} == {
        "status_honest": "pass", "grounded": "fail", "reason_given": "pass", "clear_confirm": "na"}
    assert meta["judge_disagree"] == 1.0 and meta["attempts"] == 2
    _, meta = hillclimb.combine([p(), p()])
    assert meta["judge_disagree"] == 0.0


def test_harness_gate_blocks_until_approved(tmp_path, monkeypatch):
    monkeypatch.setattr(hillclimb, "FLOW", tmp_path)
    monkeypatch.setattr(hillclimb, "STATE", tmp_path / "_state.json")
    assert hillclimb.main(["--variant", "baseline", "--dry-run"]) == 2
    assert hillclimb.main(["--approve-harness"]) == 0
    assert hillclimb.main(["--variant", "baseline", "--dry-run"]) == 0
    state = hillclimb.load_state()
    assert state["metrics"][0]["id"] == "reply_ok" and state["goal"]["hold"] == ["code_pass"]
