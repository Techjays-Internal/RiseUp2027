"""Writes the trace of each run to `<folder>/<run_id>/trace.json`."""

import pathlib

from utility_driven_rag_agent.gathering.domain import traces


class FileTraceSink:
    """Keeps traces as JSON files.

    Implements `gathering_service.TraceSink`.
    """

    def __init__(self, folder: pathlib.Path) -> None:
        """Initializes the sink.

        Args:
            folder: Where run folders are created. Made on first use.
        """
        self._folder = folder

    def write(self, trace: traces.Trace) -> str:
        """Writes the trace and returns the path of the file."""
        target = self._folder / trace.run_id / "trace.json"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(trace.model_dump_json(indent=2) + "\n", "utf-8")
        return str(target)
