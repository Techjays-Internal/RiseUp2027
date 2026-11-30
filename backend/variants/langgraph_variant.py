"""Variant A (current production implementation): LangGraph.

Thin wrapper around the real graph.py logic, reusing the exact same code —
this file exists only so the comparison harness can call all three variants
through one uniform interface. See backend/app/coverage/graph.py for the
real implementation; nothing is duplicated here.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from unittest.mock import patch

from app.coverage import graph as graph_module


def run(conn, event_id: str, mock_fn) -> dict:
    with patch.object(graph_module, "call_ranker", mock_fn):
        return graph_module.run_coverage_agent(conn, event_id)
