"""Locate UI text in the Flutter app and edit .arb translation files safely."""
from __future__ import annotations

import json
import re
from pathlib import Path

L10N = Path("lib/l10n")
TEMPLATE = L10N / "app_en.arb"
_PLACEHOLDER = re.compile(r"\{(\w+)\}")
_DART_STRING = re.compile(r"""(?<![\w$])(?:const\s+)?Text\(\s*(['"])(.+?)\1""")


def _read_arb(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _write_arb(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _line_of(path: Path, key: str) -> int:
    for i, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if line.strip().startswith(f'"{key}"'):
            return i
    return 0


def find_text(app_dir: Path, query: str) -> list[dict]:
    """Match an exact key, or visible wording (case-insensitive substring), in the English .arb and in
    hard-coded Text('...') widgets under lib/."""
    app_dir = Path(app_dir)
    q = query.strip().casefold()
    arb_path = app_dir / TEMPLATE
    arb = _read_arb(arb_path)
    texts = {k: v for k, v in arb.items() if not k.startswith("@") and isinstance(v, str)}
    hits = []
    if query.strip() in texts:
        keys = [query.strip()]
    else:
        squashed = re.sub(r"[\s_\-]+", "", q)  # "onboarding title" -> "onboardingtitle"
        keys = [k for k, v in texts.items()
                if q and (q in v.casefold() or (len(squashed) >= 4 and squashed in k.casefold()))]
    for k in keys:
        hits.append({"key": k, "file": str(TEMPLATE), "line": _line_of(arb_path, k), "text": texts[k], "kind": "arb"})
    for dart in sorted((app_dir / "lib").rglob("*.dart")):
        if "l10n" in dart.parts:
            continue
        for i, line in enumerate(dart.read_text(encoding="utf-8").splitlines(), 1):
            for m in _DART_STRING.finditer(line):
                if q and q in m.group(2).casefold():
                    hits.append({"key": None, "file": str(dart.relative_to(app_dir)), "line": i,
                                 "text": m.group(2), "kind": "hardcoded"})
    return hits


def check_arb_change(app_dir: Path, key: str, new_text: str) -> None:
    """Raise ValueError if the change can't be applied safely (unknown key, dropped placeholder)."""
    arb = _read_arb(Path(app_dir) / TEMPLATE)
    if key not in arb or key.startswith("@"):
        raise ValueError(f"key '{key}' not found in {TEMPLATE}")
    missing = set(_PLACEHOLDER.findall(arb[key])) - set(_PLACEHOLDER.findall(new_text))
    if missing:
        raise ValueError(f"new text drops placeholder(s) {sorted(missing)} used by the app; keep them, e.g. {{name}}")


def apply_arb_change(app_dir: Path, key: str, new_text: str, decision_id: str) -> list[str]:
    """Edit the English text for `key`, point its description at `decision_id`, and flag other locales
    as needing translation. Returns the stale locale codes. All files are prepared before any is written."""
    app_dir = Path(app_dir)
    check_arb_change(app_dir, key, new_text)
    arb_path = app_dir / TEMPLATE
    arb = _read_arb(arb_path)
    arb[key] = new_text
    meta = arb.setdefault(f"@{key}", {})
    base = re.sub(r"\s*Latest decision: D-\d+", "", meta.get("description", "")).strip()
    meta["description"] = f"{base}. Latest decision: {decision_id}".lstrip(". ")
    writes = [(arb_path, arb)]
    stale = []
    for other in sorted((app_dir / L10N).glob("app_*.arb")):
        if other.name == TEMPLATE.name:
            continue
        data = _read_arb(other)
        if key in data:
            data.setdefault(f"@{key}", {})["description"] = f"needs translation ({decision_id})"
            writes.append((other, data))
            stale.append(other.stem.split("_", 1)[1])
    for path, data in writes:
        _write_arb(path, data)
    return stale
