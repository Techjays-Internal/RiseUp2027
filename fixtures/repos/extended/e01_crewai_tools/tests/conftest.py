import sys
import types


class _Plain:
    def __init__(self, **kwargs):
        self.__dict__.update(kwargs)


class _Crew(_Plain):
    def kickoff(self):
        return "stub"


crewai = types.ModuleType("crewai")
crewai.Agent = _Plain
crewai.Task = _Plain
crewai.Crew = _Crew
crewai_tools = types.ModuleType("crewai.tools")


def _tool(arg):
    if callable(arg):
        return arg
    return lambda fn: fn


crewai_tools.tool = _tool
crewai.tools = crewai_tools
sys.modules["crewai"] = crewai
sys.modules["crewai.tools"] = crewai_tools

requests = types.ModuleType("requests")
requests.get = None
sys.modules["requests"] = requests
