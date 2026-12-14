import sys
import types

for name in ("httpx",):
    sys.modules[name] = types.ModuleType(name)
sys.modules["httpx"].post = None
