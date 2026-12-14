import contextlib
import sys
import types


class Agent:
    def __init__(self, name, instructions, tools=(), handoffs=()):
        self.name, self.instructions, self.tools, self.handoffs = name, instructions, list(tools), list(handoffs)


class Runner:
    last = None

    @staticmethod
    def run_sync(agent, question):
        Runner.last = (agent.name, question)
        return types.SimpleNamespace(final_output=f"{agent.name}:{question}")


mod = types.ModuleType("agents")
mod.Agent = Agent
mod.Runner = Runner
mod.function_tool = lambda fn: fn
mod.trace = lambda name, group_id=None: contextlib.nullcontext()
sys.modules["agents"] = mod
