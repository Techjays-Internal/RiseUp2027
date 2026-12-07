"""Check a model file: `uv run python -m luna.importers <file>` prints its clashes and whether each has a verified fix.

A building file (with storeys) is checked storey by storey, each storey as its own scene."""
from __future__ import annotations

import sys
from pathlib import Path

from .. import geometry
from ..scene import scene_from_dict
from . import ImportFailed, import_file
from .building import split_building


def _report(scene, has_fix) -> None:
    clashes = geometry.detect(scene)
    print(f"{len(clashes)} clash(es)")
    for c in clashes:
        a, b = scene.elements[c.a], scene.elements[c.b]
        fix = "" if has_fix is None else ("  fix: yes" if has_fix(scene, c.id) else "  fix: NO")
        print(f"  {c.id} {c.kind:<9} {a.id} {a.name}  x  {b.id} {b.name}{fix}")


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print("usage: python -m luna.importers <file.csv|json|ifc|pdf>")
        return 2
    path = Path(argv[0])
    try:
        imp = import_file(path.name, path.read_bytes())
    except ImportFailed as ex:
        print(f"IMPORT FAILED: {ex}")
        return 1
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "evals"))
        from solver import has_fix  # type: ignore
    except ImportError:
        has_fix = None
    if imp.scene.get("storeys"):
        print(f"{imp.scene['title']}  [{imp.source}]  building: {len(imp.scene['elements'])} elements on "
              f"{len(imp.scene['storeys'])} storeys")
        for w in imp.warnings:
            print(f"  warning: {w}")
        for part in split_building(imp.scene):
            scene = scene_from_dict(part["scene"])
            print(f"\n[{part['storey']}] {part['storey_name']}  {len(scene.elements)} elements, "
                  f"void {scene.void_bottom} to {scene.void_top} mm")
            _report(scene, has_fix)
        return 0
    scene = scene_from_dict(imp.scene)
    print(f"{scene.title}  [{imp.source}]  {len(scene.elements)} elements, void {scene.void_bottom}-{scene.void_top} mm")
    for w in imp.warnings:
        print(f"  warning: {w}")
    _report(scene, has_fix)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
