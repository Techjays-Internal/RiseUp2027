import json

import alb_latency as alb


def lvl(start, end, c=1, **kw):
    return {"started_at": start, "ended_at": end, "concurrency": c, **kw}


def test_minutes_covers_partial_minutes():
    assert alb.minutes(lvl(59.0, 121.0)) == {0, 1, 2}
    assert alb.minutes(lvl(60.0, 119.9)) == {1}


def test_exclusive_minutes_drop_shared_ones():
    windows = [("b", "r1", 1, {0, 1, 2, 3}), ("b", "r1", 4, {3, 4}), ("b", "r2", 1, {4})]
    assert alb.exclusive_minutes(("b", "r1", 1), windows) == [0, 1, 2]
    assert alb.exclusive_minutes(("b", "r1", 4), windows) == []          # both minutes shared -> null
    assert alb.exclusive_minutes(("b", "r2", 1), windows) == []


def test_all_windows_spans_every_bench_file(tmp_path):
    for label, levels in (("a", [lvl(0, 130)]), ("b", [lvl(125, 200, 4)]), ("local", [{"concurrency": 1}])):
        (tmp_path / f"bench-{label}.json").write_text(json.dumps({"label": label, "routes": {"r": {"levels": levels}}}))
    w = alb.all_windows(tmp_path)
    assert [(x[0], x[2]) for x in w] == [("a", 1), ("b", 4)]               # untimed (local) runs are ignored
    assert alb.exclusive_minutes(("a", "r", 1), w) == [0, 1]               # minute 2 is shared with bench b


def test_summarise_median_p50_max_p95_and_cpu_only_for_model_route():
    pts = [({"p50": 0.2, "p95": 0.5}, 40.0), ({"p50": 0.4, "p95": 0.9}, 80.0), ({"p50": 0.3, "p95": 0.6}, None)]
    assert alb.summarise(pts, model_route=True) == {"server_p50_ms": 300.0, "server_p95_ms": 900.0, "model_cpu_max_pct": 80.0}
    assert alb.summarise(pts, model_route=False)["model_cpu_max_pct"] is None
    assert alb.summarise([(None, None)], model_route=True) == {"server_p50_ms": None, "server_p95_ms": None,
                                                               "model_cpu_max_pct": None}


def test_mark_shared_nulls_server_values():
    l = lvl(0, 10, server_p50_ms=1.0, server_p95_ms=2.0, model_cpu_max_pct=3.0)
    alb.mark_shared(l)
    assert l["server_p50_ms"] is None and l["server_p95_ms"] is None and l["model_cpu_max_pct"] is None
    assert l["server_shared_minute"] is True
