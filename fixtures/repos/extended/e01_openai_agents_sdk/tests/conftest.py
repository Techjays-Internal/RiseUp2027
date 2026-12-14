import sys
import types

agents = types.ModuleType("agents")


class _Bag:
    def __init__(self, **kwargs):
        self.__dict__.update(kwargs)


class Agent(_Bag):
    pass


class RunConfig(_Bag):
    pass


class Runner:
    @staticmethod
    def run_sync(agent, input, **kwargs):
        raise RuntimeError("network disabled in tests")


agents.Agent = Agent
agents.RunConfig = RunConfig
agents.Runner = Runner
agents.function_tool = lambda fn: fn
sys.modules["agents"] = agents
