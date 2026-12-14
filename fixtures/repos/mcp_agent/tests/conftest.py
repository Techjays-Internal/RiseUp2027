import sys
import types


class FastMCP:
    def __init__(self, name):
        self.name = name

    def tool(self):
        return lambda fn: fn

    def run(self):
        pass


for name in ("mcp", "mcp.server", "mcp.server.fastmcp", "anthropic"):
    sys.modules[name] = types.ModuleType(name)
sys.modules["mcp.server.fastmcp"].FastMCP = FastMCP
sys.modules["anthropic"].Anthropic = object
