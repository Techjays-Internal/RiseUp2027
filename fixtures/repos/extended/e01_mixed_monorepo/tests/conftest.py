import sys
import types

anthropic = types.ModuleType("anthropic")
anthropic.Anthropic = object
sys.modules["anthropic"] = anthropic
