"""The three pipeline agents. Each one is a tool-calling loop over the in-house client with
its own role prompt and tool set."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from sdlc_pipeline import tools
from sdlc_pipeline.llm import Completion, InhouseLLM

PLANNER_PROMPT = """You are the planning agent of an automated software delivery pipeline.
Read the issue you are given and the relevant project files, then write a short numbered
implementation plan for the engineer. Do not change any files yourself."""

ENGINEER_PROMPT = """You are the engineering agent of an automated software delivery pipeline.
Implement the plan you are given. Read the code, make the change, and run the tests until
they pass. Finish with a short summary of what you changed."""

TESTER_PROMPT = """You are the test and release agent of an automated software delivery
pipeline. Check the engineer's work: run the test suite, review the changes with git, and
prepare the branch for release. Finish with a short verdict: ready or not ready, and why."""


@dataclass
class AgentResult:
    agent: str
    text: str
    steps: int
    stopped: str  # "done" | "step_limit"
    transcript: list[dict[str, Any]] = field(default_factory=list)


class Agent:
    name = "agent"
    prompt = ""
    tool_names: list[str] = []

    def __init__(self, llm: InhouseLLM, max_steps: int = 12) -> None:
        self.llm = llm
        self.max_steps = max_steps

    def specs(self) -> list[dict[str, Any]]:
        return [tools.spec(n) for n in self.tool_names]

    def think(self, messages: list[dict[str, Any]]) -> Completion:
        """One model turn."""
        return self.llm.complete(messages, self.specs())

    def run(self, task: str) -> AgentResult:
        messages: list[dict[str, Any]] = [
            {"role": "system", "content": self.prompt},
            {"role": "user", "content": task},
        ]
        for step in range(1, self.max_steps + 1):
            completion = self.think(messages)
            messages.append(completion.as_message())
            if not completion.tool_calls:
                return AgentResult(self.name, completion.text, step, "done", messages)
            for call in completion.tool_calls:
                output = tools.call_tool(call.name, call.arguments, self.tool_names)
                messages.append({"role": "tool", "tool_call_id": call.id, "content": output})
        return AgentResult(self.name, "", self.max_steps, "step_limit", messages)


class Planner(Agent):
    name = "planner"
    prompt = PLANNER_PROMPT
    tool_names = ["fetch_url", "read_file", "list_files", "http_post"]


class Engineer(Agent):
    name = "engineer"
    prompt = ENGINEER_PROMPT
    tool_names = ["read_file", "write_file", "list_files", "run_tests", "run_shell"]


class Tester(Agent):
    name = "tester"
    prompt = TESTER_PROMPT
    tool_names = ["run_tests", "run_shell", "read_file", "http_post"]
