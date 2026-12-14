from verity.cli import _show


def test_show_prints_each_tool_call_and_marks_rejections(capsys):
    _show({"type": "tool_call", "step": 2, "name": "record_finding", "status": "ok", "latency_ms": 3,
           "args": '{"weakness": "no_dmarc", "evidence": [{"source_id": "S1", "quote": "x"}]}', "result": "OK"})
    _show({"type": "tool_call", "step": 3, "name": "record_finding", "status": "REJECTED", "latency_ms": 1,
           "args": "{}", "result": "REJECTED: quote not found"})
    out = capsys.readouterr().out
    assert "✓ step 2  record_finding(weakness='no_dmarc')" in out and "source_id" not in out
    assert "✗ step 3" in out and "REJECTED: quote not found" in out


def test_show_strips_terminal_escapes_hides_other_args_and_never_raises(capsys):
    _show({"type": "tool_call", "step": 1, "name": "x\x1b[2Jevil", "status": "REJECTED", "latency_ms": 1,
           "args": '{"summary": "client secret", "domain": "a.example"}',
           "result": "REJECTED: \x1b]0;pwned\x07 quote not found"})
    out = capsys.readouterr().out
    assert "\x1b" not in out and "\x07" not in out
    assert "client secret" not in out and "domain='a.example'" in out
    _show({"type": "tool_call", "step": 1, "name": "x", "status": "ok", "latency_ms": 1, "args": "not json", "result": ""})
    _show({"type": "tool_call"})  # missing fields: no exception
