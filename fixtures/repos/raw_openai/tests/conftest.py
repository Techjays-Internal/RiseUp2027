import sys
import types

for name in ("openai", "requests"):
    sys.modules[name] = types.ModuleType(name)
sys.modules["openai"].OpenAI = object
sys.modules["requests"].get = None
