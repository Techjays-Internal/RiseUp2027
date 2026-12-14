import sys
import types

for name in ("anthropic", "httpx"):
    sys.modules[name] = types.ModuleType(name)
sys.modules["anthropic"].AsyncAnthropic = object
sys.modules["httpx"].AsyncClient = None
