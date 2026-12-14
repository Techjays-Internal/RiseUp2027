"""backfill_usage: past runs/*.jsonl model calls become LlmCall rows, once (in-memory SQLite)."""

import io
import json

from django.core.management import call_command
from django.utils import timezone

from tests import test_usage  # sets up Django and gives the in-memory LlmCall table

db, DB = test_usage.db, test_usage.DB


def _call(run_id, turn, tokens_in, tokens_out, cost, **extra):
    """A model_call trace event shaped like agent/trace.py writes it."""
    return {
        "run_id": run_id,
        "t_ms": 1500.0 * turn,
        "event": "model_call",
        "turn": turn,
        "model": "scripted",
        "latency_ms": 12.5,
        "input_tokens": tokens_in,
        "output_tokens": tokens_out,
        "est_cost_usd": cost,
        "cost_basis": "list price",
        "stop_reason": "tool_use",
        **extra,
    }


def _write_run(folder, run_id, *events, bad=""):
    lines = [json.dumps({"run_id": run_id, "t_ms": 0.1, "event": "run_start"})]
    lines += [json.dumps(e) for e in events] + ([bad] if bad else [])
    (folder / f"{run_id}.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")


def _backfill(folder, *args):
    out = io.StringIO()
    call_command("backfill_usage", "--runs-dir", str(folder), "--database", DB, *args, stdout=out)
    return out.getvalue()


def _runs(folder):
    old, new = "20261101-090000-aaaaaa", "20261210-090000-bbbbbb"
    _write_run(folder, old, _call(old, 1, 3000, 600, 0.02), _call(old, 2, 3500, 200, 0.015))
    _write_run(folder, new, _call(new, 1, 100, 50, None, prompt="p", response="r"))
    return old, new


def test_backfill_creates_one_row_per_model_call(db, tmp_path):
    old, new = _runs(tmp_path)
    assert "created 3" in _backfill(tmp_path)
    rows = list(db.order_by("created_at"))
    got = [(r.run_id, r.input_tokens, r.output_tokens, r.est_cost_usd) for r in rows]
    assert got == [(old, 3000, 600, 0.02), (old, 3500, 200, 0.015), (new, 100, 50, None)]
    assert {r.source for r in rows} == {"weather-agent"}
    assert (rows[0].prompt, rows[0].latency_ms, rows[0].model) == ("", 12.5, "scripted")
    assert (rows[2].prompt, rows[2].response) == ("p", "r")
    # run_id time is local (TIME_ZONE) plus the event's t_ms
    assert timezone.localtime(rows[0].created_at).isoformat().startswith("2026-11-01T09:00:01.5")


def test_second_run_adds_nothing(db, tmp_path):
    _runs(tmp_path)
    _backfill(tmp_path)
    assert "created 0" in _backfill(tmp_path)
    assert db.count() == 3


def test_dry_run_counts_but_writes_nothing(db, tmp_path):
    _runs(tmp_path)
    assert "would create 3" in _backfill(tmp_path, "--dry-run")
    assert db.count() == 0


def test_bad_lines_are_counted_and_skipped(db, tmp_path):
    run = "20261205-080000-cccccc"
    no_tokens = {"run_id": run, "event": "model_call", "model": "m"}
    _write_run(tmp_path, run, _call(run, 1, 10, 5, 0.001), no_tokens, bad="{not json")
    out = _backfill(tmp_path)
    assert "created 1" in out and "bad lines 2" in out
    assert db.count() == 1


def test_since_keeps_only_later_runs(db, tmp_path):
    _, new = _runs(tmp_path)
    assert "created 1" in _backfill(tmp_path, "--since", "2026-12-01")
    assert list(db.values_list("run_id", flat=True)) == [new]


def test_email_in_old_prompt_is_redacted_on_save(db, tmp_path):
    run = "20261206-080000-dddddd"
    _write_run(tmp_path, run, _call(run, 1, 1, 1, 0.0, prompt=f"mail {test_usage.EMAIL}"))
    _backfill(tmp_path)
    assert db.get().prompt == "mail [REDACTED_EMAIL]"
