"""export_dashboard.py: widget handling without AWS (the boto3 calls are not exercised)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import export_dashboard as ed  # noqa: E402


def test_metric_widgets_keep_their_definition_and_get_the_time_window():
    body = {"widgets": [
        {"type": "metric", "properties": {"title": "ALB p95", "metrics": [["AWS/ApplicationELB", "TargetResponseTime"]], "stat": "p95"}},
        {"type": "text", "properties": {"markdown": "# Cost model\nstack $/h ÷ requests"}},
    ]}
    reqs = ed.widget_requests(body, "-PT120M", "P0D")
    assert [(i, k) for i, k, _ in reqs] == [(1, "metric"), (2, "text")]
    metric = reqs[0][2]
    assert metric["metrics"] == [["AWS/ApplicationELB", "TargetResponseTime"]] and metric["stat"] == "p95"
    assert (metric["start"], metric["end"]) == ("-PT120M", "P0D")
    assert reqs[1][2]["markdown"].startswith("# Cost model")
    assert "start" not in body["widgets"][0]["properties"]          # the dashboard definition is not modified


def test_slug_is_file_safe():
    assert ed.slug("Self-hosted $ per 1,000 requests") == "self-hosted-per-1-000-requests"
    assert ed.slug("") == "panel"
