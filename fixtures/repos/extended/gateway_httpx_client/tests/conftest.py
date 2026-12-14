import sys
import types

for name in ("httpx", "requests"):
    sys.modules[name] = types.ModuleType(name)
sys.modules["httpx"].Client = object
sys.modules["requests"].post = None
