from pathlib import Path

import pytest

from autobi.demo import build_demo
from autobi.sources import FileSource, SqlSource, Workspace


@pytest.fixture(scope="session")
def demo_dir(tmp_path_factory) -> Path:
    return build_demo(tmp_path_factory.mktemp("demo"))


@pytest.fixture
def workspace(demo_dir, tmp_path) -> Workspace:
    return Workspace(
        sources=[SqlSource("billing", f"sqlite:///{demo_dir}/billing.db"), FileSource("crm", demo_dir / "crm")],
        notes="Revenue means paid invoices only.",
        profile_path=tmp_path / "profile.md",
    )
