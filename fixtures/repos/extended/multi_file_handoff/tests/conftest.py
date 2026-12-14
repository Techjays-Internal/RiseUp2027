import sys
import types

sys.modules["anthropic"] = types.ModuleType("anthropic")
sys.modules["anthropic"].Anthropic = object
