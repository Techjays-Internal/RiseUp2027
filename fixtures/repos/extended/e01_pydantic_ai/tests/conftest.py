import sys
import types


class _Agent:
    def __init__(self, model=None, **kwargs):
        self.model = model
        self.kwargs = kwargs

    def tool_plain(self, func):
        return func

    def run_sync(self, prompt, **kwargs):
        raise RuntimeError("network disabled in tests")


mod = types.ModuleType("pydantic_ai")
mod.Agent = _Agent
sys.modules["pydantic_ai"] = mod
