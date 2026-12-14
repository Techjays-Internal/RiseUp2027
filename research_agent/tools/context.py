"""Shared state for ONE agent run.

Tools need to remember a few things across calls - e.g. which pages were really
fetched, so write_report can reject citations to pages the agent never read.
"""

from collections.abc import Callable
from dataclasses import dataclass, field


@dataclass
class ToolContext:
    max_pages: int = 8
    min_domains: int = 3  # write_report needs sources from this many different websites
    fetched_urls: set[str] = field(default_factory=set)  # pages successfully read
    report_path: str | None = None  # set when write_report succeeds -> run is done
    wrapping_up: bool = False  # budget hit: accept a partial report even with < min_domains sites
    # Human-in-the-loop: asked before write_report saves a file. None = approve automatically
    # (evals, scripts, `--yes`). Gets (title, markdown, sources) and returns True to save.
    confirm: Callable[[str, str, list[dict]], bool] | None = None
    declined: bool = False  # the user said no -> the run ends without saving
