"""cold_start.py: timeline arithmetic and the safety switch (no AWS calls)."""
from datetime import UTC, datetime

import pytest

import cold_start


def test_timeline_from_ecs_timestamps():
    t0 = datetime(2026, 12, 12, 10, 0, 0, tzinfo=UTC).timestamp()
    task = {"createdAt": datetime(2026, 12, 12, 10, 0, 2, tzinfo=UTC),
            "pullStartedAt": datetime(2026, 12, 12, 10, 0, 20, tzinfo=UTC),
            "pullStoppedAt": datetime(2026, 12, 12, 10, 1, 0, tzinfo=UTC),
            "startedAt": datetime(2026, 12, 12, 10, 1, 5, tzinfo=UTC)}
    r = cold_start.timeline(t0, task, t0 + 80.25, "first_token")
    assert r == {"task_created_s": 2.0, "image_pull_started_s": 20.0, "image_pulled_s": 60.0,
                 "container_started_s": 65.0, "first_token_s": 80.2}


def test_missing_steps_stay_none_and_summary_skips_them():
    r = cold_start.timeline(0.0, {"createdAt": 1.0}, None, "first_healthy")
    assert r["image_pulled_s"] is None and r["first_healthy_s"] is None
    s = cold_start.summarise([{"a_s": 10.0, "b_s": None}, {"a_s": 14.0, "b_s": None}, {"a_s": 11.0, "b_s": None}])
    assert s == {"a_s": {"median": 11.0, "min": 10.0, "max": 14.0, "n": 3}}


def test_task_ip():
    task = {"attachments": [{"details": [{"name": "subnetId", "value": "subnet-1"},
                                         {"name": "privateIPv4Address", "value": "10.0.1.5"}]}]}
    assert cold_start.task_ip(task) == "10.0.1.5" and cold_start.task_ip({}) is None


def test_refuses_without_the_explicit_flag(monkeypatch):
    monkeypatch.setattr("sys.argv", ["cold_start.py", "--service", "gateway"])
    with pytest.raises(SystemExit, match="refusing"):
        cold_start.main()
