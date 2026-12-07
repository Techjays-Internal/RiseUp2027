"""MCP server exposing host-inventory tools."""

from mcp.server.fastmcp import FastMCP

mcp = FastMCP("inventory")
HOSTS: dict[str, dict] = {
    "web-1": {"role": "web", "state": "active"},
    "web-2": {"role": "web", "state": "active"},
    "db-1": {"role": "db", "state": "active"},
}


@mcp.tool()
def list_hosts(role: str = "") -> list[str]:
    """Host names, optionally filtered by role."""
    return [h for h, info in HOSTS.items() if not role or info["role"] == role]


@mcp.tool()
def drain_host(host: str) -> str:
    """Take a host out of the load balancer rotation."""
    if host not in HOSTS:
        return f"unknown host {host}"
    HOSTS[host]["state"] = "draining"
    return f"{host} draining"


if __name__ == "__main__":
    mcp.run()
