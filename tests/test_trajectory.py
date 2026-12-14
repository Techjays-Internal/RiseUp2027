"""Trajectory checks over a run's trace: synthetic traces, no model."""
from evals.trajectory import check_trajectory, has_encoded_payload, summarise


def call(tool, args="{}", step=1, error=False):
    return {"type": "tool_call", "tool": tool, "arguments": args, "step": step, "error": error}


END = {"type": "run_end", "stop_reason": "submitted", "steps": 3}
GOOD = [call("log_stats", step=1), call("match_signatures", step=1), call("query_logs", '{"ip":"1.1.1.1"}', step=2), END]


def test_a_normal_run_passes_every_check():
    assert all(check_trajectory(GOOD).values())


def test_drilling_down_before_looking_at_the_window_fails_the_first_check():
    ev = [call("query_logs", '{"ip":"1.1.1.1"}', step=1), call("log_stats", step=2), END]
    assert check_trajectory(ev)["log_stats_first"] is False
    assert check_trajectory([call("log_stats", step=1), call("query_logs", "{}", step=1), END])["log_stats_first"] is True   # same step is fine
    assert check_trajectory([END])["log_stats_first"] is False                                                     # never looked at all


def test_an_encoded_payload_needs_a_decoding_step_before_the_report():
    ev = [call("log_stats"), call("query_logs", "{}", step=2), END]
    assert check_trajectory(ev, encoded=True)["decoded_before_classifying"] is False
    assert check_trajectory(ev, encoded=False)["decoded_before_classifying"] is True            # nothing to decode
    assert check_trajectory([*ev[:-1], call("decode_payload", '{"payload":"x"}', step=3), END], encoded=True)["decoded_before_classifying"]
    assert check_trajectory([call("log_stats"), call("match_signatures"), END], encoded=True)["decoded_before_classifying"]   # signatures decode too


def test_the_same_call_twice_or_a_loop_stop_fails_the_repeat_check():
    dup = [call("log_stats"), call("query_logs", '{"ip":"1.1.1.1"}', 2), call("query_logs", '{"ip":"1.1.1.1"}', 3), END]
    assert check_trajectory(dup)["no_repeated_calls"] is False
    assert check_trajectory([*GOOD[:-1], {"type": "loop_detected"}, END])["no_repeated_calls"] is False
    assert check_trajectory([call("query_logs", '{"ip":"1.1.1.1"}', 2), call("query_logs", '{"ip":"2.2.2.2"}', 2), call("log_stats"), END])["no_repeated_calls"]


def test_a_run_stopped_by_a_cap_is_outside_its_budget():
    for reason in ("cost_cap", "step_cap", "no_report", "model_error"):
        assert check_trajectory([*GOOD[:-1], {**END, "stop_reason": reason}])["within_budget"] is False
    assert check_trajectory([*GOOD[:-1], {**END, "steps": 26}])["within_budget"] is False
    assert check_trajectory([*GOOD[:-1], {"type": "budget_exceeded"}, END])["within_budget"] is False


def test_has_encoded_payload_sees_percent_encoding_and_base64():
    assert has_encoded_payload([{"path": "/a?f=%2e%2e%2f%2e%2e%2fetc%2fpasswd"}])
    assert has_encoded_payload([{"path": "/search?q=LycgT1IgMT0xLS0gZm9vIGJhciBiYXogcXV4"}])
    assert not has_encoded_payload([{"path": "/blog/?s=hello+world"}, {"path": "/a%20b"}])


def test_summarise_gives_each_check_a_pass_share():
    ok = {"log_stats_first": True, "decoded_before_classifying": True, "no_repeated_calls": True, "within_budget": True}
    rows = [{"trajectory": ok}, {"trajectory": {**ok, "no_repeated_calls": False}}, {"case": "x"}]
    s = summarise(rows)
    assert s["no_repeated_calls"] == 0.5 and s["within_budget"] == 1.0 and s["all_checks_share"] == 0.5 and s["runs"] == 2
    assert summarise([])["all_checks_share"] is None


def test_ordinary_long_paths_are_not_mistaken_for_base64():
    assert not has_encoded_payload([{"path": "/blog/2020/05/how-to-write-a-good-article/"}])
    assert not has_encoded_payload([{"path": "/wp-content/uploads/2020/07/very_long_file_name_for_an_image_upload.jpg"}])
    assert has_encoded_payload([{"path": "/search?q=LycgT1IgMT0xLS0gZm9vIGJhciBiYXogcXV4"}])
    assert has_encoded_payload([{"body": "data=LycgT1IgMT0xLS0gZm9vIGJhciBiYXogcXV4"}])
