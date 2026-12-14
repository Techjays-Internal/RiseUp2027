import sys
import types

for name in ("anthropic",):
    sys.modules[name] = types.ModuleType(name)
sys.modules["anthropic"].Anthropic = object
