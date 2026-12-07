import sys
import types

mod = types.ModuleType("requests")
mod.RequestException = OSError
mod.get = mod.post = None
sys.modules["requests"] = mod
