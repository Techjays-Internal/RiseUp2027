"""Derive the run outcome from what the action tools recorded, never from model text."""

PRIORITY = ["cancelled", "refunded", "replaced", "pending_approval", "escalated", "refused", "replied_only"]


def derive_outcome(actions: list[dict]) -> str:
    found = set()
    for a in actions:
        if a["type"] == "reply":
            found.add("refused" if a.get("kind") == "refusal" else "replied_only")
        else:
            found.add(a["type"])
    for outcome in PRIORITY:
        if outcome in found:
            return outcome
    return "no_reply"
