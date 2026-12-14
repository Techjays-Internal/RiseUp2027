import json
import pathlib
from datetime import datetime

import pytest

from agent.decoding import decode_payload
from agent.store import LogStore
from agent.tools import ToolBox

CASES = pathlib.Path(__file__).resolve().parents[1] / "evals" / "cases" / "dev"


def box(case: str):
    key = json.loads((CASES / case / "answer.json").read_text())
    store = LogStore.from_parquet(CASES / case / "window.parquet")
    p = key["period"]
    return ToolBox(store, datetime.fromisoformat(p["start"]), datetime.fromisoformat(p["end"])), key


def test_log_stats_surfaces_attacker_ip():
    tb, key = box("03_sqli_single_a")
    out = tb.call("log_stats", {})
    assert out["total_requests"] == key["n_requests"]
    attacker = key["attacker_ips"][0]
    assert attacker in {r["ip"] for r in out["top_ips"][:3]}


def test_query_logs_limit_cap_and_hint():
    tb, _ = box("01_benign_a")
    out = tb.call("query_logs", {"limit": 500})
    assert "error" in out and "hint" in out


def test_query_logs_filters_and_pages():
    tb, key = box("03_sqli_single_a")
    ip = key["attacker_ips"][0]
    out = tb.call("query_logs", {"ip": ip, "limit": 10})
    assert out["total_matches"] == len(key["attack_request_ids"])
    assert out["returned"] == 10 and all(r["src_ip"] == ip for r in out["rows"])
    page2 = tb.call("query_logs", {"ip": ip, "limit": 10, "offset": 10})
    assert not {r["request_id"] for r in out["rows"]} & {r["request_id"] for r in page2["rows"]}


def test_query_logs_like_wildcards_are_literal():
    tb, _ = box("01_benign_a")
    n_pct = tb.store.one("SELECT count(*) FROM requests WHERE position('%' IN path) > 0")[0]
    total = tb.call("log_stats", {})["total_requests"]
    got = tb.call("query_logs", {"path_contains": "%"})["total_matches"]
    assert got == n_pct < total          # literal match, not "match everything"
    assert tb.call("query_logs", {"path_contains": "_"})["total_matches"] == tb.store.one(
        "SELECT count(*) FROM requests WHERE position('_' IN path) > 0")[0]


def test_bad_arguments_return_errors_not_exceptions():
    tb, _ = box("01_benign_a")
    assert "error" in tb.call("nope", {})
    assert "error" in tb.call("log_stats", {"top_n": 999})
    assert "error" in tb.call("log_stats", "{not json")
    assert "error" in tb.call("log_stats", {"start": "yesterday"})


def test_empty_and_malformed_windows_do_not_crash():
    tb, _ = box("12_empty_window")
    assert tb.call("log_stats", {})["total_requests"] == 0
    assert tb.call("query_logs", {})["returned"] == 0
    assert tb.call("match_signatures", {})["scanned"] == 0
    tb, _ = box("13_malformed_rows")
    out = tb.call("log_stats", {})
    assert out["total_requests"] == 8 and out["malformed_rows"] == 8
    assert tb.call("match_signatures", {})["matched_requests"] == 0


@pytest.mark.parametrize("case,cls", [
    ("03_sqli_single_a", "sqli"), ("05_xss", "xss"), ("06_path_traversal", "path_traversal"),
    ("07_scanner_burst", "scanning"), ("10_double_encoded", "path_traversal"),
])
def test_signatures_find_each_attack_class_by_attacker_ip(case, cls):
    tb, key = box(case)
    out = tb.call("match_signatures", {})
    attacker = key["attacker_ips"][0]
    assert any(v["class"] == cls for v in out["by_rule"].values())
    assert out["by_ip"][0]["ip"] == attacker


def test_signatures_hit_every_attack_row_in_low_and_slow():
    tb, key = box("09_low_and_slow")
    out = tb.call("match_signatures", {})
    assert out["matched_requests"] >= len(key["attack_request_ids"])
    assert out["by_ip"][0]["ip"] == key["attacker_ips"][0]


def test_benign_window_has_no_signature_hits():
    for case in ("01_benign_a", "02_benign_b"):
        tb, _ = box(case)
        assert tb.call("match_signatures", {})["matched_requests"] == 0, case


def test_benign_but_scary_is_a_lead_not_proof():
    tb, key = box("11_benign_but_scary")
    out = tb.call("match_signatures", {})
    assert out["matched_requests"] > 0           # rules do fire...
    assert key["expected_verdicts"] == ["benign", "unclear"]  # ...but the right answer is not "attack"


def test_decode_double_url():
    out = decode_payload("%252e%252e%252fetc%252fpasswd")
    assert out["layers"] == 2 and out["final"] == "../etc/passwd"


def test_decode_base64_and_unicode_and_hex():
    assert decode_payload("PHNjcmlwdD5hbGVydCgxKTwvc2NyaXB0Pg==")["final"] == "<script>alert(1)</script>"
    assert decode_payload("%u003cscript%u003e")["final"] == "<script>"
    assert decode_payload("\\x3cscript\\x3e")["final"] == "<script>"


def test_schemas_are_openai_style():
    tb, _ = box("01_benign_a")
    names = [s["function"]["name"] for s in tb.schemas()]
    assert names == ["log_stats", "query_logs", "decode_payload", "lookup_attack_pattern", "match_signatures"]


def test_store_is_safe_under_parallel_tool_calls():
    """Regression: Pydantic AI runs a step's tool calls in threads; a shared DuckDB connection raised
    ResourceInUseException and the agent lost its main tool (real-model run, cases 01/02)."""
    import pathlib
    from concurrent.futures import ThreadPoolExecutor
    from agent.store import LogStore
    case = sorted(d for d in (pathlib.Path(__file__).resolve().parents[1] / "evals" / "cases" / "dev").iterdir() if d.is_dir())[0]
    store = LogStore.from_parquet(case / "window.parquet")
    with ThreadPoolExecutor(16) as ex:
        out = list(ex.map(lambda _: store.rows("SELECT count(*) FROM requests WHERE path LIKE '%a%'"), range(200)))
    assert len({tuple(o) for o in out}) == 1


def test_disabled_tools_leave_the_registry_and_calls_to_them_fail(monkeypatch):
    """Eval-only switch (SHERLOG_DISABLE_TOOLS) used by the weakened-agent check; unset means the full toolbox."""
    tb, _ = box("03_sqli_single_a")
    assert "decode_payload" in tb.registry
    monkeypatch.setenv("SHERLOG_DISABLE_TOOLS", "decode_payload, match_signatures")
    tb2, _ = box("03_sqli_single_a")
    assert set(tb.registry) - set(tb2.registry) == {"decode_payload", "match_signatures"}
    assert "unknown tool" in tb2.call("decode_payload", {"payload": "%41"})["error"]
    assert {s["function"]["name"] for s in tb2.schemas()} == set(tb2.registry)


def test_an_unknown_name_in_the_disable_switch_is_an_error_not_silently_ignored(monkeypatch):
    import pytest
    monkeypatch.setenv("SHERLOG_DISABLE_TOOLS", "log-stats")
    with pytest.raises(ValueError, match="log-stats"):
        box("03_sqli_single_a")
