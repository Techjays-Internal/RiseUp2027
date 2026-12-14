import sys
import types

for name in ("litellm", "requests"):
    sys.modules[name] = types.ModuleType(name)
sys.modules["litellm"].completion = None
sys.modules["requests"].get = None
