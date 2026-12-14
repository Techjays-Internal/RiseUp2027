"""Wire the crew together and run one task."""

import os
import sys

from anthropic import Anthropic

from crew.coder import Coder
from crew.planner import Planner
from crew.reviewer import Reviewer
from crew.router import Router


def build(client: Anthropic | None = None) -> Router:
    client = client or Anthropic()
    model = os.environ.get("CREW_MODEL", "claude-sonnet")
    router = Router()
    router.register("planner", Planner(client, model))
    router.register("coder", Coder(client, model))
    router.register("reviewer", Reviewer(client, model))
    return router


def run(task: str, client: Anthropic | None = None) -> dict:
    return build(client).hand_off("planner", {"task": task})


if __name__ == "__main__":
    print(run(" ".join(sys.argv[1:]) or "Add a /health endpoint")["status"])
