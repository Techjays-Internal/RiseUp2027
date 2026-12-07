"""Reviewer agent: approves the code or sends it back to the coder once."""

from anthropic import Anthropic

SYSTEM = "Review the code. Reply APPROVE, or REVISE followed by what to fix."


class Reviewer:
    def __init__(self, client: Anthropic, model: str) -> None:
        self.client, self.model = client, model

    def run(self, payload: dict, router) -> dict:
        resp = self.client.messages.create(
            model=self.model, max_tokens=512, system=SYSTEM,
            messages=[{"role": "user", "content": payload["code"]}],
        )
        verdict = resp.content[0].text
        if verdict.startswith("REVISE") and not payload.get("notes"):
            return router.hand_off("coder", {**payload, "notes": verdict})
        return {**payload, "status": "approved" if verdict.startswith("APPROVE") else "rejected"}
