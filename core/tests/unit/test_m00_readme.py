"""M00 acceptance — core/README.md documents every model with a valid example; every
package depends on telltale-core."""

from __future__ import annotations

import json
import re
import tomllib
from pathlib import Path

from telltale_core import examples, models

ROOT = Path(__file__).resolve().parents[3]
README = ROOT / "core" / "README.md"


def test_readme_has_valid_example_per_model() -> None:
    text = README.read_text()
    blocks = dict(re.findall(r"### (\w+)\n\n```json\n(.*?)\n```", text, re.S))
    assert set(blocks) == set(examples.ALL)
    for name, body in blocks.items():
        model = getattr(models, name)
        model.model_validate(json.loads(body))


def test_every_package_depends_on_core() -> None:
    root = tomllib.loads((ROOT / "pyproject.toml").read_text())
    for member in root["tool"]["uv"]["workspace"]["members"]:
        if member == "core":
            continue
        deps = tomllib.loads((ROOT / member / "pyproject.toml").read_text())["project"]
        assert any(d.startswith("telltale-core") for d in deps["dependencies"]), member
