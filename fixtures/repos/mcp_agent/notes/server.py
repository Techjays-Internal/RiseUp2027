"""MCP server exposing note tools."""

from mcp.server.fastmcp import FastMCP

mcp = FastMCP("notes")
NOTES: dict[str, str] = {}


@mcp.tool()
def add_note(title: str, body: str) -> str:
    """Save a note."""
    NOTES[title] = body
    return f"saved {title}"


@mcp.tool()
def search_notes(query: str) -> list[str]:
    """Titles of notes containing the query."""
    return [t for t, b in NOTES.items() if query.lower() in (t + b).lower()]


if __name__ == "__main__":
    mcp.run()
