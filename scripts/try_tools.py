"""Run each tool BY HAND (no Claude involved) to see exactly what Claude will receive.

Run:  uv run python scripts/try_tools.py "your search query"

This is a learning script: it shows that tools are just normal Python functions.
In the agent, Claude decides which tool to call and with what arguments;
here, we make those decisions ourselves.
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from research_agent.tools import TOOL_SCHEMAS, ToolContext, run_tool


def show(title: str, data) -> None:
    print(f"\n{'=' * 70}\n{title}\n{'=' * 70}")
    print(json.dumps(data, indent=2, ensure_ascii=False)[:2500])


query = sys.argv[1] if len(sys.argv) > 1 else "qdrant vector database features"
ctx = ToolContext(max_pages=3, min_domains=1)  # demo reads one page, so relax the 3-website rule

# 0. What Claude sees: just names, descriptions and input schemas
show("TOOL DEFINITIONS SENT TO CLAUDE (names only)", [t["name"] for t in TOOL_SCHEMAS])

# 1. Search  (in the agent, Claude would write this query itself)
search = run_tool("web_search", {"query": query, "max_results": 3}, ctx)
show(f"1) web_search(query={query!r})", search)

if not search.get("results"):
    sys.exit("No search results - try another query.")

# 2. Fetch the first result  (in the agent, Claude would choose which URL)
url = search["results"][0]["url"]
page = run_tool("fetch_page", {"url": url}, ctx)
preview = {**page, "text": (page.get("text") or "")[:600] + " ...[preview cut]"} if "text" in page else page
show(f"2) fetch_page(url={url!r})", preview)

# 3a. write_report with a FAKE source -> should be rejected (anti-hallucination check)
bad = run_tool(
    "write_report",
    {"title": "Test", "markdown": "A claim [1].", "sources": [{"id": 1, "url": "https://made-up.example.com"}]},
    ctx,
)
show("3a) write_report citing a page that was NEVER fetched -> expect 'rejected'", bad)

# 3b. write_report citing the page we really fetched -> should be saved
if "text" in page:
    good = run_tool(
        "write_report",
        {
            "title": f"Tool test - {query}",
            "markdown": f"This is a manual tool test. The first result was **{page.get('title') or url}** [1].",
            "sources": [{"id": 1, "url": url, "title": page.get("title", "")}],
        },
        ctx,
    )
    show("3b) write_report citing the fetched page -> expect 'saved'", good)
