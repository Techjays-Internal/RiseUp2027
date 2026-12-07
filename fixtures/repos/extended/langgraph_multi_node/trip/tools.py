"""Tools available to the research node."""

from langchain_core.tools import tool

FLIGHTS = [
    {"origin": "AMS", "dest": "LIS", "price": 120, "depart": "08:10"},
    {"origin": "AMS", "dest": "LIS", "price": 95, "depart": "21:40"},
]


@tool
def find_flights(origin: str, dest: str) -> list[dict]:
    """Find flights between two airport codes."""
    return [f for f in FLIGHTS if f["origin"] == origin and f["dest"] == dest]


TOOLS = [find_flights]
