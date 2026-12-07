import sys
import types

mod = types.ModuleType("anthropic")
mod.Anthropic = lambda: types.SimpleNamespace(messages=None)
sys.modules["anthropic"] = mod
