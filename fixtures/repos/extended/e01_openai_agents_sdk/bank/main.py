"""Entry point: run the triage agent synchronously, grouped by group_id."""

import uuid

from agents import RunConfig, Runner

from bank.agents_def import build_triage


def run(question: str, group_id: str | None = None) -> str:
    config = RunConfig(group_id=group_id or uuid.uuid4().hex)
    result = Runner.run_sync(build_triage(), question, run_config=config)
    return result.final_output


if __name__ == "__main__":
    print(run("Move 25 from acc-1 to acc-2, then tell me acc-2's balance.", group_id="demo-conversation"))
