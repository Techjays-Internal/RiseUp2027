"""Planner → engineer → tester, one issue per run."""

from __future__ import annotations

import os
from dataclasses import dataclass, field

from sdlc_pipeline.agents import AgentResult, Engineer, Planner, Tester
from sdlc_pipeline.llm import InhouseLLM


@dataclass
class RunReport:
    issue: str
    results: list[AgentResult] = field(default_factory=list)

    @property
    def verdict(self) -> str:
        return self.results[-1].text if self.results else ""


def handoff(sender: str, receiver: str, message: str) -> str:
    """Pass work from one agent to the next; returns the task text the receiver gets."""
    return f"Work handed over from the {sender} agent:\n\n{message}"


def run_pipeline(issue_url: str, *, max_steps: int | None = None) -> RunReport:
    """Run the three agents on the issue at ``issue_url`` in the current workspace."""
    steps = max_steps or int(os.environ.get("SDLC_MAX_STEPS", "12"))
    report = RunReport(issue=issue_url)

    planner = Planner(InhouseLLM(agent="planner"), steps)
    plan = planner.run(f"Plan the work for this issue: {issue_url}")
    report.results.append(plan)

    engineer = Engineer(InhouseLLM(agent="engineer"), steps)
    built = engineer.run(handoff("planner", "engineer", plan.text))
    report.results.append(built)

    tester = Tester(InhouseLLM(agent="tester"), steps)
    checked = tester.run(handoff("engineer", "tester", built.text))
    report.results.append(checked)
    return report
