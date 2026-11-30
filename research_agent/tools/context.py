"""Shared state for ONE agent run.

Tools need to remember a few things across calls - e.g. which pages were really
fetched, so write_report can reject citations to pages the agent never read.
"""

from dataclasses import dataclass, field


@dataclass
class ToolContext:
    max_pages: int = 8
    min_domains: int = 3  # write_report needs sources from this many different websites
    fetched_urls: set[str] = field(default_factory=set)  # pages successfully read
    report_path: str | None = None  # set when write_report succeeds -> run is done
