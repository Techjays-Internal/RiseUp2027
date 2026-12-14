import sys
import types

for name in ("requests",):
    sys.modules[name] = types.ModuleType(name)
sys.modules["requests"].post = None
