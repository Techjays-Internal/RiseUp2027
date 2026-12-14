import os
import tempfile

import pytest

# Before any priorauth import: the API opens its SQLite checkpointer at import time, and tests must
# never touch the real .checkpoints/checkpoints.sqlite (a running Docker API may have it open).
os.environ["PRIORAUTH_CHECKPOINT_DB"] = os.path.join(tempfile.mkdtemp(prefix="priorauth-test-"), "checkpoints.sqlite")

from priorauth import tracing  # noqa: E402


@pytest.fixture(autouse=True)
def _isolated_traces(tmp_path, monkeypatch):
    """Keep test traces out of the repo's traces/ folder."""
    monkeypatch.setattr(tracing, "TRACES_DIR", tmp_path)
    monkeypatch.setattr(tracing, "_TRACERS", {})
