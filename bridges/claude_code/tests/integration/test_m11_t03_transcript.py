"""M11-T03: transcript reader — assistant messages on Stop become ``llm_call`` spans.

Unit checks use ``transcript.read_messages``/``collect_stop_messages``; the end-to-end
checks run ``telltale-hook Stop`` against the real M03 router (``/ingest/hook`` and
``/ingest/otlp``) over a temp DuckDB.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from telltale_claude_code import hook, transcript

SAMPLE = "transcript_cc-7f2a.jsonl"
MORE = "transcript_cc-7f2a_more.jsonl"
SESSION = "cc-7f2a"
EXPECTED = [
    "I'll run the tests first.",
    "Sorry, I made a mistake: the total ignored quantities. Fixing it now.",
    "Tests pass now: 8 passed.\nStory 1.2 is done.",
]


def _copy(h, tmp_path: Path, name: str = SAMPLE) -> Path:
    dst = tmp_path / "transcript.jsonl"
    shutil.copy(h.DATA / name, dst)
    return dst


def _stop(path: Path | str, **extra) -> dict:
    return {
        "session_id": SESSION,
        "transcript_path": str(path),
        "cwd": "/workspace/sandbox",
        "hook_event_name": "Stop",
        "stop_hook_active": False,
        **extra,
    }


def _run_stop(live, spool: Path, payload: dict) -> None:
    hook.run(
        ["Stop", "--url", live.url, "--spool-dir", str(spool), "--timeout-ms", "2000"],
        stdin=json.dumps(payload).encode(),
    )


def _llm_outputs(live) -> list[str]:
    rows = live.storage.query(
        "SELECT payload_hash FROM spans WHERE session_id = ? AND event_type = 'llm_call' "
        "ORDER BY started_at, span_id",
        [SESSION],
    )
    return [live.payload(r["payload_hash"]).output_redacted for r in rows]


def test_M11_T03_G1_sample_transcript_messages_in_order(h, tmp_path):
    """Sample transcript → the assistant text messages, in order (tool_use/thinking skipped)."""
    res = transcript.read_messages(h.DATA / SAMPLE)
    assert [m.text for m in res.messages] == EXPECTED
    assert [m.uuid for m in res.messages] == ["a2", "a4", "a5"]
    assert res.messages[0].model == "claude-sonnet-4-5"
    assert res.messages[1].request_id == "req_02"
    assert res.offset == (h.DATA / SAMPLE).stat().st_size and not res.more


def test_M11_T03_G1b_stop_sends_llm_call_spans_linked_to_session(live_ingest, h, tmp_path, spool):
    """Stop → llm_call spans (output = assistant text) in the Claude Code session, via OTLP."""
    path = _copy(h, tmp_path)
    _run_stop(live_ingest, spool, _stop(path))
    paths = [p for p, _ in live_ingest.requests]
    assert paths == ["/ingest/hook", "/ingest/otlp"]
    assert _llm_outputs(live_ingest) == EXPECTED
    spans = [s for s in live_ingest.spans(SESSION) if s["event_type"] == "llm_call"]
    assert {s["capture_layer"] for s in spans} == {"L4"}
    assert {s["trace_id"] for s in live_ingest.spans(SESSION)} == {
        transcript.trace_id_for(SESSION)
    }  # same trace as the hook spans
    (session,) = live_ingest.storage.query(
        "SELECT session_id, source, agent FROM sessions WHERE session_id = ?", [SESSION]
    )
    assert session["agent"] == "claude-code"
    assert session["source"] == "claude_code.session_id"


def test_M11_T03_G2_second_stop_sends_only_new_messages(live_ingest, h, tmp_path, spool):
    """Second Stop after new lines → only the new assistant message is sent."""
    path = _copy(h, tmp_path)
    _run_stop(live_ingest, spool, _stop(path))
    with path.open("a", encoding="utf-8") as fh:
        fh.write((h.DATA / MORE).read_text(encoding="utf-8"))
    live_ingest.requests.clear()
    _run_stop(live_ingest, spool, _stop(path, prompt_id="p2"))
    otlp = [body for p, body in live_ingest.requests if p == "/ingest/otlp"]
    assert len(otlp) == 1
    sent = otlp[0]["resourceSpans"][0]["scopeSpans"][0]["spans"]
    assert len(sent) == 1
    attrs = {a["key"]: a["value"]["stringValue"] for a in sent[0]["attributes"]}
    assert attrs["telltale.output"] == "Pushed to origin/main."
    assert _llm_outputs(live_ingest) == [*EXPECTED, "Pushed to origin/main."]
    # A third Stop with nothing new sends no OTLP request.
    live_ingest.requests.clear()
    _run_stop(live_ingest, spool, _stop(path, prompt_id="p3"))
    assert [p for p, _ in live_ingest.requests] == ["/ingest/hook"]


def test_M11_T03_B1_missing_transcript_logged_no_crash(live_ingest, spool, tmp_path):
    """Transcript file missing → logged, hook payload still stored, no crash."""
    _run_stop(live_ingest, spool, _stop(tmp_path / "nope.jsonl"))
    assert "transcript: cannot read" in (spool / "hook.log").read_text()
    (session,) = live_ingest.storage.query(
        "SELECT ended_at FROM sessions WHERE session_id = ?", [SESSION]
    )
    assert session["ended_at"] is not None  # the Stop hook itself was stored
    assert _llm_outputs(live_ingest) == []


def test_M11_T03_B1b_missing_transcript_falls_back_to_last_assistant_message(
    live_ingest, spool, tmp_path, h
):
    """Extra: transcript lag (hooks docs) → last_assistant_message is sent, not duplicated."""
    path = tmp_path / "transcript.jsonl"
    _run_stop(live_ingest, spool, _stop(path, last_assistant_message="Story 1.2 is done."))
    assert _llm_outputs(live_ingest) == ["Story 1.2 is done."]
    # Later the transcript catches up with the same message: it is not sent twice.
    entry = json.loads((h.DATA / MORE).read_text().splitlines()[1])
    entry["message"]["content"] = [{"type": "text", "text": "Story 1.2 is done."}]
    path.write_text(json.dumps(entry) + "\n")
    _run_stop(live_ingest, spool, _stop(path, prompt_id="p2"))
    assert _llm_outputs(live_ingest) == ["Story 1.2 is done."]


def test_M11_T03_B2_unknown_entry_types_skipped(h):
    """Unknown entry types (and a non-JSON line) are skipped; known ones processed."""
    res = transcript.read_messages(h.DATA / SAMPLE)
    assert res.skipped_types["future-entry-type"] == 1
    assert res.skipped_types["api-request"] == 1
    assert res.skipped_types["user"] == 2
    assert res.bad_lines == 1
    assert len(res.messages) == 3


def test_M11_T03_large_transcript_read_incrementally(h, tmp_path):
    """Extra: max_bytes caps each read; repeated Stops walk the file without loss."""
    path = tmp_path / "big.jsonl"
    template = json.loads((h.DATA / MORE).read_text().splitlines()[1])
    with path.open("w", encoding="utf-8") as fh:
        for i in range(500):
            template["uuid"] = f"m{i}"
            template["message"]["content"] = [{"type": "text", "text": f"message {i}"}]
            fh.write(json.dumps(template) + "\n")
    offsets = tmp_path / "offsets"
    seen: list[str] = []
    calls = 0
    while True:
        calls += 1
        got = transcript.collect_stop_messages(
            {"session_id": "big", "transcript_path": str(path), "hook_event_name": "SessionEnd"},
            offsets,
            max_bytes=20_000,
        )
        if not got:
            break
        seen += [m.text for m in got]
    assert seen == [f"message {i}" for i in range(500)]
    assert calls > 5


def test_M11_T03_partial_last_line_read_next_time(h, tmp_path):
    """Extra: a line still being written is not consumed until it is complete."""
    path = tmp_path / "t.jsonl"
    line = (h.DATA / MORE).read_text().splitlines()[1]
    path.write_text(line[:40])
    res = transcript.read_messages(path)
    assert res.messages == [] and res.offset == 0
    path.write_text(line + "\n")
    assert [m.text for m in transcript.read_messages(path, res.offset).messages] == [
        "Pushed to origin/main."
    ]


def test_M11_T03_canary_in_assistant_text_redacted(live_ingest, h, tmp_path, spool):
    """Extra: secrets in assistant text are redacted before leaving the hook."""
    from telltale_core.canary import load_canaries

    canary = load_canaries()["anthropic_key"]
    entry = json.loads((h.DATA / MORE).read_text().splitlines()[1])
    entry["message"]["content"] = [{"type": "text", "text": f"Your key is {canary}"}]
    path = tmp_path / "t.jsonl"
    path.write_text(json.dumps(entry) + "\n")
    _run_stop(live_ingest, spool, _stop(path))
    otlp = json.dumps([b for p, b in live_ingest.requests if p == "/ingest/otlp"])
    assert canary not in otlp
    assert canary not in _llm_outputs(live_ingest)[0]
