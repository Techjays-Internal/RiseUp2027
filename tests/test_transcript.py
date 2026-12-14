import json

from support_resolver.evals.transcript import tool_calls


def _trace(path, events):
    lines = [{"type": "model_call", "step": 1}]
    lines += [{"type": "tool_call", "step": i + 2, "name": n, "args": a, "result": r} for i, (n, a, r) in enumerate(events)]
    path.write_text("\n".join(json.dumps(x) for x in lines) + "\n")
    return path


def test_tool_calls_skip_paused_and_join_segments(tmp_path):
    a = _trace(tmp_path / "r.jsonl", [("get_order", {"order_id": "O-1"}, {"order_id": "O-1"}),
                                      ("issue_refund", {"order_id": "O-1", "reason": "x"}, {"status": "paused_for_approval"})])
    b = _trace(tmp_path / "r-resume.jsonl", [("issue_refund", {"order_id": "O-1", "reason": "x"}, {"status": "refunded"}),
                                             ("send_reply", '{"message": "hi", "kind": "info"}', {"status": "sent"})])
    calls = tool_calls([a, b])
    assert [c.name for c in calls] == ["get_order", "issue_refund", "send_reply"]
    assert calls[1].result == {"status": "refunded"} and calls[2].args == {"message": "hi", "kind": "info"}
