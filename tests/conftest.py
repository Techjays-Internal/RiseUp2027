"""Put the repo root on sys.path so tests can import the top-level `evals` package."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


@pytest.fixture
def data_dir(tmp_path):
    """The seed-42, 60-invoice dataset the golden set uses."""
    from gst_recon.data.generator import generate, write

    write(generate(n=60, seed=42), tmp_path)
    return tmp_path
