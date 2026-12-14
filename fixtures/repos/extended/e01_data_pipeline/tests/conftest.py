import sys
import types

requests = types.ModuleType("requests")
requests.get = None
sys.modules["requests"] = requests
