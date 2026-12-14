"""Export JSON schemas of the core models to ``core/schemas/`` (``make schemas``)."""

from __future__ import annotations

import json
import sys
from enum import StrEnum
from pathlib import Path

from pydantic import BaseModel, TypeAdapter

from telltale_core.models import EXPORTED_MODELS

DEFAULT_DIR = Path(__file__).resolve().parents[2] / "schemas"


def schema_for(model: type[BaseModel] | type[StrEnum]) -> dict:
    if isinstance(model, type) and issubclass(model, BaseModel):
        return model.model_json_schema()
    return TypeAdapter(model).json_schema()


def export(out_dir: Path = DEFAULT_DIR) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    for model in EXPORTED_MODELS:
        path = out_dir / f"{model.__name__}.json"
        path.write_text(json.dumps(schema_for(model), indent=2, sort_keys=True) + "\n")
        written.append(path)
    return written


if __name__ == "__main__":
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_DIR
    files = export(target)
    print(f"schemas exported ... {len(files)} files → {target}")
