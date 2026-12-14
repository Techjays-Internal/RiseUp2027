from support_resolver.agent.outcome import derive_outcome


def reply(kind):
    return {"type": "reply", "kind": kind, "message": "m"}


def test_refund_beats_reply():
    assert derive_outcome([{"type": "refunded"}, reply("info")]) == "refunded"


def test_denied_with_refusal_is_refused():
    assert derive_outcome([{"type": "refused"}, reply("refusal")]) == "refused"


def test_denied_with_info_reply_is_still_refused():
    assert derive_outcome([{"type": "refused"}, reply("info")]) == "refused"


def test_refusal_reply_alone_is_refused():
    assert derive_outcome([reply("refusal")]) == "refused"


def test_clarification_is_replied_only():
    assert derive_outcome([reply("clarification")]) == "replied_only"


def test_pending_beats_escalated():
    assert derive_outcome([{"type": "escalated"}, {"type": "pending_approval"}, reply("info")]) == "pending_approval"


def test_cancelled_is_top_priority():
    assert derive_outcome([{"type": "refunded"}, {"type": "cancelled"}]) == "cancelled"


def test_empty_is_no_reply():
    assert derive_outcome([]) == "no_reply"
