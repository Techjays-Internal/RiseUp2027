import sys
import types

anthropic = types.ModuleType("anthropic")
anthropic.Anthropic = object
sys.modules["anthropic"] = anthropic


class FakeFastMCP:
    def __init__(self, name):
        self.name = name

    def tool(self):
        return lambda fn: fn

    def run(self):
        pass


mcp = types.ModuleType("mcp")
mcp_server = types.ModuleType("mcp.server")
fastmcp = types.ModuleType("mcp.server.fastmcp")
fastmcp.FastMCP = FakeFastMCP
mcp.server = mcp_server
mcp_server.fastmcp = fastmcp
sys.modules.update({"mcp": mcp, "mcp.server": mcp_server, "mcp.server.fastmcp": fastmcp})
