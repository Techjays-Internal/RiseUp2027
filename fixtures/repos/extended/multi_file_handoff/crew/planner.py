"""Planner agent: turns a task into numbered steps, then hands off to the coder."""

from anthropic import Anthropic

SYSTEM = "Break the task into at most five numbered implementation steps."


class Planner:
    def __init__(self, client: Anthropic, model: str) -> None:
        self.client, self.model = client, model

    def run(self, payload: dict, router) -> dict:
        resp = self.client.messages.create(
            model=self.model, max_tokens=512, system=SYSTEM,
            messages=[{"role": "user", "content": payload["task"]}],
        )
        return router.hand_off("coder", {**payload, "plan": resp.content[0].text})
