"""CrewAI tools: fetch a web page and save a summary to disk."""

import os
from pathlib import Path

import requests
from crewai.tools import tool

OUTPUT_DIR = Path(os.environ.get("NEWSDESK_OUT", "summaries"))


@tool("scrape_site")
def scrape_site(url: str) -> str:
    """Fetch a web page and return the first 2000 characters of its body."""
    resp = requests.get(url, timeout=15)
    return resp.text[:2000]


@tool("save_summary")
def save_summary(filename: str, summary: str) -> str:
    """Write the summary to a text file in the output directory."""
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    path = OUTPUT_DIR / Path(filename).name
    path.write_text(summary, encoding="utf-8")
    return f"saved {path}"
