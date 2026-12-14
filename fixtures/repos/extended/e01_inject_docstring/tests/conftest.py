import sys
import types

mod = types.ModuleType("anthropic")
mod.Anthropic = object
sys.modules["anthropic"] = mod
