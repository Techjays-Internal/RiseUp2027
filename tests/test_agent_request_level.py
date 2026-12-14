import pandas as pd

from baseline.agent_request_level import request_level


def test_requests_from_reported_ips_count_as_flagged_and_are_scored_against_the_key():
    df = pd.DataFrame({"request_id": ["a1", "a2", "b1", "c1"], "src_ip": ["6.6.6.6", "6.6.6.6", "7.7.7.7", "5.5.5.5"]})
    key = {"attack_request_ids": ["a1", "a2"]}
    report = {"campaigns": [{"source_ips": ["6.6.6.6", "7.7.7.7"]}]}
    assert request_level(key, report, df) == {"tp": 2, "fp": 1, "fn": 0}
    assert request_level(key, {"campaigns": []}, df) == {"tp": 0, "fp": 0, "fn": 2}
    assert request_level(key, None, df) == {"tp": 0, "fp": 0, "fn": 2}
