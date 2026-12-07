"""Tool 3: write_report - submit the final cited report. Calling it ends the run.

It VALIDATES before saving: every source must be a page that fetch_page really read,
and every [n] citation must point to a listed source. If anything is wrong it returns
the problems so Claude can fix them and call it again.
"""

import re
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse

from .context import ToolContext

SCHEMA = {
    "name": "write_report",
    "description": (
        "Submit the final research report. Call this exactly once, when research is done. "
        "`markdown` is the report body: a short summary, key findings with inline citations "
        "like [1] or [2][3], and a note on any conflicting or uncertain evidence. `sources` "
        "lists every cited page; each url MUST be a page you read with fetch_page. If the "
        "evidence is insufficient to answer, say so clearly in the report instead of guessing."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "title": {"type": "string", "description": "Short report title."},
            "markdown": {"type": "string", "description": "Report body in Markdown with [n] citations."},
            "sources": {
                "type": "array",
                "description": "Numbered sources; id n matches citation [n].",
                "items": {
                    "type": "object",
                    "properties": {
                        "id": {"type": "integer"},
                        "url": {"type": "string"},
                        "title": {"type": "string"},
                    },
                    "required": ["id", "url"],
                },
            },
        },
        "required": ["title", "markdown", "sources"],
    },
}

OUTPUT_DIR = Path("outputs")


def write_report(title: str, markdown: str, sources: list[dict], ctx: ToolContext) -> dict:
    problems = []

    source_ids = {s["id"] for s in sources}
    for s in sources:
        if s["url"] not in ctx.fetched_urls:
            problems.append(f"Source [{s['id']}] {s['url']} was never read with fetch_page.")

    cited_ids = {int(n) for n in re.findall(r"\[(\d+)\]", markdown)}
    for n in sorted(cited_ids - source_ids):
        problems.append(f"Citation [{n}] has no matching entry in sources.")

    # Source diversity guard (added after evals showed reports built on only 1-2 websites).
    # Exempt: honest "insufficient evidence" reports, and runs whose page budget is used up
    # and runs that are wrapping up after hitting a budget (so this can never trap the agent).
    domains = {urlparse(s["url"]).netloc.lower().removeprefix("www.") for s in sources}
    admits_gap = "insufficient evidence" in markdown.lower()
    budget_left = len(ctx.fetched_urls) < ctx.max_pages
    if sources and not admits_gap and budget_left and not ctx.wrapping_up and len(domains) < ctx.min_domains:
        problems.append(
            f"Only {len(domains)} different website(s) cited ({', '.join(sorted(domains))}); at least "
            f"{ctx.min_domains} are required. Search for and read pages from OTHER independent sites "
            "(not the vendors or the same site again), then call write_report again. If you truly "
            "cannot find more, say 'insufficient evidence' for the parts you could not verify."
        )

    if problems:
        return {"status": "rejected", "problems": problems, "hint": "Fix these and call write_report again."}

    # Guard: a WRITE action needs the user's OK (the check runs only after the report is valid,
    # so the user is never asked about a report that would be rejected anyway).
    if ctx.confirm is not None and not ctx.confirm(title, markdown, sources):
        ctx.declined = True
        return {"status": "not_saved", "reason": "The user declined to save this report.",
                "hint": "Do not call write_report again. The run is over."}

    # Save the report as a Markdown file
    OUTPUT_DIR.mkdir(exist_ok=True)
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:50] or "report"
    path = OUTPUT_DIR / f"{datetime.now():%Y%m%d-%H%M%S}-{slug}.md"
    source_lines = "\n".join(f"{s['id']}. [{s.get('title') or s['url']}]({s['url']})" for s in sources)
    if not sources:
        source_lines = "_No reliable sources were found._"
    path.write_text(f"# {title}\n\n{markdown}\n\n## Sources\n\n{source_lines}\n", encoding="utf-8")

    ctx.report_path = str(path)
    return {"status": "saved", "path": str(path)}
