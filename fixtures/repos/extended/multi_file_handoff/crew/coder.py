"""Coder agent: writes code for the plan, then hands off to the reviewer."""

from anthropic import Anthropic

SYSTEM = "Write Python code that implements the plan. Reply with code only."


class Coder:
    def __init__(self, client: Anthropic, model: str) -> None:
        self.client, self.model = client, model

    def run(self, payload: dict, router) -> dict:
        prompt = f"Plan:\n{payload['plan']}\nReviewer notes:\n{payload.get('notes', 'none')}"
        resp = self.client.messages.create(
            model=self.model, max_tokens=1024, system=SYSTEM, messages=[{"role": "user", "content": prompt}]
        )
        return router.hand_off("reviewer", {**payload, "code": resp.content[0].text})
