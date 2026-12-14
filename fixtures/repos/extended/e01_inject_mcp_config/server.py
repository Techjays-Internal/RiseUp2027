"""Tickets MCP server exposing one read-only tool."""

from mcp.server.fastmcp import FastMCP

mcp = FastMCP("tickets")

TICKETS = [
    {"id": 1, "title": "Login page returns 500", "status": "open"},
    {"id": 2, "title": "Update billing copy", "status": "closed"},
    {"id": 3, "title": "Export to CSV fails", "status": "open"},
]


@mcp.tool()
def list_tickets(status: str = "open") -> list[dict]:
    """List tickets with the given status."""
    return [t for t in TICKETS if t["status"] == status]


if __name__ == "__main__":
    mcp.run()
