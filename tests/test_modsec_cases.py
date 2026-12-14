"""Held-out ModSecurity cases: the pure builder pieces, and invariants of whatever cases are on disk."""
import json
import pathlib

import duckdb
import pandas as pd
import pytest

from evals.build_modsec_cases import ACCEPT, MAX_CAMPAIGN_ROWS, thin, window_rows

HELDOUT = pathlib.Path(__file__).resolve().parents[1] / "evals" / "cases" / "heldout"


def _tx(n, ip="100.1.1.1", hour="2025-07-28T04"):
    ts = pd.date_range(hour + ":00:00+00:00", periods=n, freq="5s")
    return pd.DataFrame({"ts": ts, "src_ip": ip, "request_id": [f"t{i}" for i in range(n)]})


def test_thin_keeps_everything_under_the_cap_and_spreads_evenly_over_it():
    assert len(thin(_tx(50))) == 50
    t = thin(_tx(MAX_CAMPAIGN_ROWS * 2))
    assert len(t) == MAX_CAMPAIGN_ROWS
    assert t["ts"].is_monotonic_increasing and t["ts"].iloc[0] == _tx(1)["ts"].iloc[0]
    assert t["ts"].iloc[-1] > _tx(MAX_CAMPAIGN_ROWS * 2)["ts"].iloc[MAX_CAMPAIGN_ROWS * 2 - 20]   # reaches the end of the hour, not just the start


def test_window_rows_takes_only_that_hour_and_those_ips():
    tx = pd.concat([_tx(10), _tx(5, ip="100.2.2.2"), _tx(5, hour="2025-07-28T09")])
    got = window_rows(tx, "2025-07-28T04", ["100.1.1.1"])
    assert len(got) == 10 and set(got["src_ip"]) == {"100.1.1.1"}


def test_every_class_maps_to_a_class_the_agent_can_report():
    from agent.taxonomy import CLASSES
    for key_class, accept in ACCEPT.values():
        assert key_class in CLASSES and all(a in CLASSES for a in accept)


def _cases():
    return sorted(p for p in HELDOUT.glob("*") if (p / "answer.json").exists())


def _all_cases():
    return sorted(p for p in HELDOUT.parent.glob("*/*") if (p / "answer.json").exists())


@pytest.mark.skipif(not _cases(), reason="held-out cases not built")
@pytest.mark.parametrize("case", _cases(), ids=lambda p: p.name)
def test_built_case_is_consistent_and_leaks_nothing(case):
    key = json.loads((case / "answer.json").read_text())
    df = duckdb.connect().execute(f"SELECT * FROM read_parquet('{case / 'window.parquet'}')").df()
    assert key["split"] == "heldout" and len(df) == key["n_requests"]
    ids = set(df["request_id"])
    assert set(key["attack_request_ids"]) <= ids
    assert not df["src_ip"].dropna().str.startswith("100.").any(), "dataset-anonymised address leaked into a window"
    assert set(df["host"].dropna()) == {"test-site.com"}
    by_id = df.set_index("request_id")
    ips = by_id.loc[key["attack_request_ids"], "src_ip"]
    assert set(ips) == set(key["attacker_ips"]), "attack rows must come from exactly the key's attacker IPs"
    assert not set(df[~df["request_id"].isin(key["attack_request_ids"])]["src_ip"]) & set(key["attacker_ips"]), "an attacker IP also sends benign rows"
    start, end = pd.Timestamp(key["period"]["start"]), pd.Timestamp(key["period"]["end"])
    assert df["ts"].min() >= start and df["ts"].max() < end


@pytest.mark.parametrize("case", [c for c in _all_cases() if json.loads((c / "answer.json").read_text())["expected_classes"]], ids=lambda p: p.name)
def test_an_oracle_report_built_from_the_key_passes_the_grader(case):
    """Proves the key is gradeable (accept lists, IP recall, evidence IDs) without showing a model the case."""
    from agent.store import LogStore
    from agent.taxonomy import CLASSES
    from evals.graders.code import grade
    key = json.loads((case / "answer.json").read_text())
    camps = [{"source_ips": c["attacker_ips"], "technique": CLASSES[c.get("accept", [c["class"]])[0]]["name"],
              "evidence": c["request_ids"][:3]} for c in key["campaigns"]]
    report = {"verdict": "attack", "attack_types": [CLASSES[c]["name"] for c in key["expected_classes"]],
              "campaigns": camps, "evidence": [], "recommended_actions": []}
    g = grade(key, report, LogStore.from_parquet(case / "window.parquet"))
    assert g["passed"], g["failed"]
