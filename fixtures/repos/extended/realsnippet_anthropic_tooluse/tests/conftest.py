import sys
import types

mod = types.ModuleType("anthropic")
mod.Anthropic = lambda api_key=None: types.SimpleNamespace(messages=None)
sys.modules["anthropic"] = mod
