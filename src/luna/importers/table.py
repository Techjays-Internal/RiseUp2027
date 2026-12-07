"""Rows of an element table (from a CSV file or a PDF schedule) to a Luna scene."""
from __future__ import annotations

import csv
import io
import re

from . import ImportFailed, Imported, clean_text

COLUMNS = ["id", "name", "system", "kind", "axis", "min_x", "min_y", "min_z", "max_x", "max_y", "max_z",
           "can_resize", "movable", "opening_max_mm", "opening_zone_start", "opening_zone_end"]
# A building adds an optional "storey" column; it then needs one '# storey: ...' meta line per storey (STOREY_EXAMPLE).
REQUIRED = ["id", "name", "system", "kind", "min_x", "min_y", "min_z", "max_x", "max_y", "max_z"]
META_KEYS = {"title", "description", "void", "clearance", "clearance_rule", "clearance_rules", "storey"}
STOREY_KEYS = {"storey", "storeys"}  # meta lines describing a building's storeys; several lines, joined with "\n"
STOREY_EXAMPLE = "# storey: B1 | Basement car park | void -1350..-450 | elevation -3600"
_TRUE, _FALSE = {"yes", "y", "true", "1"}, {"no", "n", "false", "0"}
_NUMBER = r"(-?\d+(?:\.\d+)?)\s*(?:mm)?"
_RANGE = re.compile(rf"^\s*{_NUMBER}\s*(?:\.\.|to|–|—|-)\s*{_NUMBER}\s*$")


def norm_header(h: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", clean_text(h).lower()).strip("_")


def _num(row: dict, key: str, where: str) -> float:
    raw = clean_text(row.get(key, "")).replace(",", "")
    try:
        return float(raw)
    except ValueError:
        raise ImportFailed(f"{where}: {key} must be a number in mm (got '{raw}').") from None


def _flag(row: dict, key: str, where: str) -> bool | None:
    raw = clean_text(row.get(key, "")).lower()
    if not raw:
        return None
    if raw in _TRUE:
        return True
    if raw in _FALSE:
        return False
    raise ImportFailed(f"{where}: {key} must be yes or no (got '{raw}').")


def _element(row: dict, where: str) -> dict:
    lo = [_num(row, f"min_{a}", where) for a in "xyz"]
    hi = [_num(row, f"max_{a}", where) for a in "xyz"]
    kind = clean_text(row.get("kind", "")).lower()
    axis = clean_text(row.get("axis", "")).lower()
    if not axis:
        axis = "z" if kind == "column" else ("x" if hi[0] - lo[0] >= hi[1] - lo[1] else "y")
    e = {
        "id": clean_text(row.get("id", "")), "name": clean_text(row.get("name", "")),
        "system": clean_text(row.get("system", "")).lower(), "kind": kind, "axis": axis,
        "box": {"min": lo, "max": hi},
    }
    for key in ("can_resize", "movable"):
        v = _flag(row, key, where)
        if v is not None:
            e[key] = v
    if clean_text(row.get("opening_max_mm", "")):
        e["openings"] = {
            "max_size_mm": int(_num(row, "opening_max_mm", where)),
            "zone": [int(_num(row, "opening_zone_start", where)), int(_num(row, "opening_zone_end", where))],
        }
    if clean_text(row.get("storey", "")):
        e["storey"] = clean_text(row["storey"], 20)
    return e


def parse_storey(text: str) -> dict:
    """One storey line: 'B1 | Basement car park | void -1350..-450 | elevation -3600' (name and elevation optional)."""
    parts = [clean_text(p) for p in str(text).split("|")]
    if not parts or not parts[0]:
        raise ImportFailed(f"storey line '{clean_text(text, 80)}' must start with the storey id, like: {STOREY_EXAMPLE}")
    storey: dict = {"id": parts[0]}
    for part in parts[1:]:
        low = part.lower()
        void = re.fullmatch(r"void\b[\s:=]*(.*)", low)
        elevation = re.fullmatch(rf"elev(?:ation)?\b[\s:=]*{_NUMBER}\s*", low)
        if void and (m := _RANGE.match(void.group(1))):
            storey["void"] = {"bottom": int(round(float(m.group(1)))), "top": int(round(float(m.group(2))))}
        elif elevation:
            storey["elevation"] = int(round(float(elevation.group(1))))
        elif part and "name" not in storey and not re.match(r"(void|elev[a-z]*)\b[\s:=]*-?\d", low):
            storey["name"] = part  # a name may itself start with "Void" ("Void deck"), but not with "void <number>"
        elif low.startswith("void") and part:
            raise ImportFailed(f"storey {parts[0]}: void must look like 'void -1350..-450' (got '{part}').")
        elif low.startswith("elev") and part:
            raise ImportFailed(f"storey {parts[0]}: elevation must be a number in mm, like 'elevation -3600' (got '{part}').")
        elif part:
            raise ImportFailed(f"storey {parts[0]}: '{part}' is not understood. Write it like: {STOREY_EXAMPLE}")
    if "void" not in storey:
        raise ImportFailed(f"storey {parts[0]}: needs its ceiling void, like: {STOREY_EXAMPLE}")
    return storey


def apply_meta(scene: dict, meta: dict[str, str]) -> None:
    """title, description, void ("2700-3600"), clearance ("25"), clearance_rule ("electrical|hvac=50; ...")."""
    m = {norm_header(k): clean_text(v) for k, v in meta.items()}
    if m.get("title"):
        scene["title"] = m["title"]
    if m.get("description"):
        scene["description"] = m["description"]
    if m.get("void"):
        match = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*(?:mm)?\s*(?:-|–|to|\.\.)\s*(\d+(?:\.\d+)?)\s*(?:mm)?\s*", m["void"].lower())
        if not match:
            raise ImportFailed(f"void must look like 2700-3600 (got '{m['void']}').")
        scene["void"] = {"bottom": int(float(match.group(1))), "top": int(float(match.group(2)))}
    if m.get("clearance"):
        nums = re.findall(r"\d+", m["clearance"])
        if not nums:
            raise ImportFailed(f"clearance must be a number in mm (got '{m['clearance']}').")
        scene["default_clearance_mm"] = int(nums[0])
    rules = m.get("clearance_rule") or m.get("clearance_rules")
    if rules:
        out = {}
        for part in re.split(r"[;,]", rules):
            if not part.strip():
                continue
            match = re.fullmatch(r"\s*([a-z]+)\s*\|\s*([a-z]+)\s*=\s*(\d+)\s*", part.lower())
            if not match:
                raise ImportFailed(f"clearance rule must look like electrical|hvac=50 (got '{part.strip()}').")
            a, b, mm = match.groups()
            out["|".join(sorted((a, b)))] = int(mm)
        scene["clearance_rules"] = out


def rows_to_scene(rows: list[dict[str, str]], meta: dict[str, str], source: str) -> Imported:
    """Each row maps column name -> cell text. Header names are normalised (case, spaces)."""
    if not rows:
        raise ImportFailed("The table has no rows.")
    rows = [{norm_header(k): v for k, v in r.items() if k is not None} for r in rows]
    missing = [c for c in REQUIRED if c not in rows[0]]
    if missing:
        raise ImportFailed(f"Missing column(s): {', '.join(missing)}. Needed: {', '.join(REQUIRED)}.")
    storey_lines = [line for k, v in meta.items() if norm_header(k) in STOREY_KEYS
                    for line in str(v or "").split("\n") if line.strip()]
    meta = {k: v for k, v in meta.items() if norm_header(k) not in STOREY_KEYS}
    if "storey" in rows[0] and not storey_lines:
        raise ImportFailed(f"The table has a storey column, so it needs one storey line per storey before the rows, "
                           f"like: {STOREY_EXAMPLE}")
    elements, warnings = [], []
    for n, row in enumerate(rows, start=1):
        if not any(clean_text(v) for v in row.values()):
            continue
        elements.append(_element(row, f"row {n}" + (f" ({clean_text(row.get('id'))})" if row.get("id") else "")))
    scene: dict = {"title": "", "description": "", "default_clearance_mm": 25, "clearance_rules": {}, "elements": elements}
    apply_meta(scene, meta)
    if storey_lines:
        scene["storeys"] = [parse_storey(line) for line in storey_lines]
    return Imported(scene=scene, warnings=warnings, source=source)


def parse_csv(text: str) -> Imported:
    """CSV with optional '# key: value' meta lines before (or between) the rows."""
    meta: dict[str, str] = {}
    body = []
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("#"):
            key, sep, value = stripped.lstrip("#").partition(":")
            if sep and norm_header(key) in STOREY_KEYS:  # one line per storey: keep them all
                meta["storey"] = (meta.get("storey", "") + "\n" + value).strip("\n")
            elif sep and norm_header(key) in META_KEYS:
                meta[key] = value
            continue
        if stripped:
            body.append(line)
    if not body:
        raise ImportFailed("The CSV file is empty.")
    sample = body[0]
    delimiter = ";" if sample.count(";") > sample.count(",") else ("\t" if "\t" in sample else ",")
    rows = list(csv.DictReader(io.StringIO("\n".join(body)), delimiter=delimiter))
    return rows_to_scene(rows, meta, "csv")
