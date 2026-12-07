import sys
import types

for name in ("openai", "httpx"):
    sys.modules[name] = types.ModuleType(name)
sys.modules["openai"].AsyncOpenAI = object
sys.modules["httpx"].AsyncClient = None
