import sys
import types

for name in ("openai",):
    sys.modules[name] = types.ModuleType(name)
sys.modules["openai"].OpenAI = object
