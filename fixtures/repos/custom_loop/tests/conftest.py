import sys
import types

sys.modules["requests"] = types.ModuleType("requests")
