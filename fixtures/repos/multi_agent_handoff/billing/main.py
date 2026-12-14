"""Run one triage conversation."""

import uuid

from agents import Runner, trace

from billing.agents_def import triage_agent


def run(question: str, conversation_id: str | None = None) -> str:
    group_id = conversation_id or str(uuid.uuid4())
    with trace("billing-desk", group_id=group_id):
        result = Runner.run_sync(triage_agent, question)
    return result.final_output


if __name__ == "__main__":
    print(run("I was double charged on inv-1"))
