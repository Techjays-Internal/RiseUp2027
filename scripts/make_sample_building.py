"""Build the synthetic multi-storey sample building "Northgate Tower (synthetic)" (deterministic, no randomness).

    uv run python scripts/make_sample_building.py            # writes samples/full-building.json and .ifc
    uv run python scripts/make_sample_building.py --check    # also prints storey -> elements, clashes, fixable

A 30 x 20 m, seven-level building on a 7.5 m column grid (x: 0, 7.5, 15, 22.5, 30 m; y: 0, 7.5, 12.5, 20 m):
B1 basement car park, G lobby and retail, L1-L4 offices, RF roof plant. A central core (x 11.25-18.75 m,
y 7.75-12.25 m) holds the lift, the stair and two riser shafts; risers (axis z) leave the shafts' faces at
x = 11.5 m (west) and x = 18.5 m (east), and every floor's mains start at those faces, touching their riser end to end.

Services are runs of straight segments that meet end to end with 90-degree turns, branches that tee off mains and
vertical drops from mains down to branch level, so the viewer can draw elbows (the building's clash settings ignore
those joints). Each storey then gets a few deliberate clashes (see CLASHES), most with a verified fix and about one
per storey without.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT_JSON = ROOT / "samples" / "full-building.json"
OUT_IFC = ROOT / "samples" / "full-building.ifc"

W = 30000                                 # building length (x), mm
GX = [0, 7500, 15000, 22500, 30000]       # column grid lines 1-5
GY = [0, 7500, 12500, 20000]              # column grid lines A-D
GRID_X = "12345"
GRID_Y = "ABCD"
CORE = (11250, 7750, 18750, 12250)        # x0, y0, x1, y1
SHAFT_FACE = 11500                        # west shaft face; the east one is W - 11500

TITLE = "Northgate Tower (synthetic)"
DESCRIPTION = ("Synthetic seven-level building, 30 x 20 m on a 7.5 m grid: basement car park, ground floor lobby "
               "and retail, four office floors and a roof plant level, with a central core and riser shafts. "
               "Dense, connected MEP runs on every floor; each storey has a few clashes, most with a verified fix.")

# id, name, elevation (finished floor), void bottom, void top (underside of the slab above), slab thickness
STOREYS = [
    ("B1", "Basement car park", -3900, -1600, -400, 300),
    ("G", "Ground floor lobby and retail", 0, 2900, 4450, 400),
    ("L1", "Level 1 offices", 4700, 7400, 8750, 250),
    ("L2", "Level 2 offices", 9000, 11700, 13050, 250),
    ("L3", "Level 3 offices", 13300, 16000, 17350, 250),
    ("L4", "Level 4 offices", 17600, 20300, 21650, 250),
    ("RF", "Roof plant level", 21950, 22250, 24350, 300),
]
ST = {s[0]: s for s in STOREYS}

RULES = {"electrical|hvac": 50, "electrical|plumbing": 100, "drainage|electrical": 100}
SETTINGS = {"ignore_system_pairs": ["structure|structure"], "ignore_connections": True}

# IFC distribution system per service (the IFC importer reads the service of a pipe from its system's name)
IFC_SYSTEM = {
    "chw": ("Chilled water", "CHILLEDWATER"), "lthw": ("Heating hot water", "HEATING"),
    "cdw": ("Condenser water", "CONDENSERWATER"), "dcw": ("Domestic cold water", "DOMESTICCOLDWATER"),
    "dhw": ("Domestic hot water", "DOMESTICHOTWATER"), "soil": ("Soil and waste", "WASTEWATER"),
    "storm": ("Storm water", "STORMWATER"), "spr": ("Sprinkler", "FIREPROTECTION"),
    "hyd": ("Fire hydrant", "FIREPROTECTION"),
}

# Riser shaft layout (west shaft; the east one is its mirror): service, y range, depth in x, system, kind, ifc service
RISERS = [
    # tag, y0, y1, depth, system, kind, service, start storey, top z
    ("RA", 8000, 8700, 600, "hvac", "duct", None, "G", 23600),
    ("CHWF", 8800, 8960, 160, "hvac", "pipe", "chw", "G", 22460),
    ("CHWR", 9010, 9170, 160, "hvac", "pipe", "chw", "G", 22460),
    ("LTHWF", 9220, 9330, 110, "hvac", "pipe", "lthw", "G", 22410),
    ("LTHWR", 9380, 9490, 110, "hvac", "pipe", "lthw", "G", 22410),
    ("DCW", 9540, 9640, 100, "plumbing", "pipe", "dcw", "B1", 21650),
    ("DHW", 9690, 9790, 100, "plumbing", "pipe", "dhw", "B1", 21650),
    ("SPR", 9840, 9954, 114, "fire", "sprinkler_main", "spr", "B1", 21650),
    ("SVP", 10100, 10260, 160, "drainage", "gravity_pipe", "soil", "B1", 23000),
    ("TRAY", 10400, 10850, 150, "electrical", "tray", None, "B1", 22400),
    ("RWP", 10960, 11070, 110, "drainage", "gravity_pipe", "storm", "B1", 21650),
    ("SA", 11120, 11920, 600, "hvac", "duct", None, "G", 23600),
]
RISER_Y = {r[0]: (r[1], r[2]) for r in RISERS}
RISER_NAMES = {
    "RA": "return air riser 700x600", "CHWF": "chilled water flow riser 150NB (insulated)",
    "CHWR": "chilled water return riser 150NB (insulated)", "LTHWF": "heating flow riser 80NB (insulated)",
    "LTHWR": "heating return riser 80NB (insulated)", "DCW": "domestic cold water riser 80NB",
    "DHW": "domestic hot water riser 80NB", "SPR": "sprinkler riser 100NB",
    "SVP": "soil and vent stack 150 dia", "TRAY": "power riser cable ladder 450x150",
    "RWP": "rainwater stack 100 dia", "SA": "supply air riser 800x600",
}


class Building:
    def __init__(self) -> None:
        self.elements: list[dict] = []
        self.context: list[dict] = []
        self.service: dict[str, str] = {}   # element id -> IFC_SYSTEM key (pipes)
        self.by_id: dict[str, dict] = {}

    def add(self, storey: str, eid: str, name: str, system: str, kind: str, axis: str,
            lo: list[int], hi: list[int], service: str | None = None, **extra) -> dict:
        full = f"{storey}-{eid}"
        assert full not in self.by_id, full
        assert all(h > l for l, h in zip(lo, hi)), (full, lo, hi)
        e = {"id": full, "name": name, "system": system, "kind": kind, "axis": axis,
             "box": {"min": list(lo), "max": list(hi)}, "storey": storey}
        if kind in ("duct", "tray") and axis != "z":
            e["can_resize"] = True
        e.update(extra)
        self.elements.append(e)
        self.by_id[full] = e
        if service:
            self.service[full] = service
        return e

    def ctx(self, storey: str, kind: str, name: str, lo: list[int], hi: list[int]) -> None:
        self.context.append({"kind": kind, "name": name, "box": {"min": list(lo), "max": list(hi)}, "storey": storey})

    def get(self, full_id: str) -> dict:
        return self.by_id[full_id]

    def move(self, full_id: str, dx: int = 0, dy: int = 0, dz: int = 0) -> None:
        b = self.by_id[full_id]["box"]
        for k in ("min", "max"):
            b[k] = [b[k][0] + dx, b[k][1] + dy, b[k][2] + dz]

    def set_box(self, full_id: str, axis: int, lo: int | None = None, hi: int | None = None) -> None:
        b = self.by_id[full_id]["box"]
        if lo is not None:
            b["min"][axis] = lo
        if hi is not None:
            b["max"][axis] = hi


class Side:
    """West-half coordinates in, mirrored about x = 15 m for the east half."""

    def __init__(self, b: Building, storey: str, side: str) -> None:
        self.b, self.storey, self.side = b, storey, side
        self.word = "west" if side == "W" else "east"

    def xs(self, x0: int, x1: int) -> tuple[int, int]:
        return (x0, x1) if self.side == "W" else (W - x1, W - x0)

    def box(self, x0, x1, y0, y1, z0, z1) -> tuple[list[int], list[int]]:
        a, c = self.xs(x0, x1)
        return [a, y0, z0], [c, y1, z1]

    def add(self, eid, name, system, kind, axis, x0, x1, y0, y1, z0, z1, service=None, **extra) -> dict:
        lo, hi = self.box(x0, x1, y0, y1, z0, z1)
        return self.b.add(self.storey, f"{eid}{self.side}", name, system, kind, axis, lo, hi, service, **extra)


# ---------------------------------------------------------------- structure

def columns(b: Building, sid: str, size: int, z0: int, z1: int, material: str) -> None:
    h = size // 2
    for j, y in enumerate(GY):
        for i, x in enumerate(GX):
            tag = f"{GRID_Y[j]}{GRID_X[i]}"
            b.add(sid, f"C{tag}", f"{sid} {material} column {tag} {size}x{size}", "structure", "column", "z",
                  [x - h, y - h, z0], [x + h, y + h, z1])


def beams(b: Building, sid: str, col: int, width: int, z0: int, z1: int, label: str, x_dir=True, y_dir=True,
          y_lines=GX, skip=()) -> None:
    """Beams spanning column to column along both grid directions. skip: ids left out (inside the core)."""
    h, w = col // 2, width // 2
    if x_dir:
        for j, y in enumerate(GY):
            for i in range(4):
                tag = f"{GRID_Y[j]}{GRID_X[i]}-{GRID_X[i + 1]}"
                if f"BX{tag}" in skip:
                    continue
                b.add(sid, f"BX{tag}", f"{sid} {label} GL-{GRID_Y[j]} {GRID_X[i]}-{GRID_X[i + 1]}", "structure", "beam",
                      "x", [GX[i] + h, y - w, z0], [GX[i + 1] - h, y + w, z1])
    if y_dir:
        for x in y_lines:
            i = GX.index(x)
            for j in range(3):
                tag = f"{GRID_X[i]}{GRID_Y[j]}-{GRID_Y[j + 1]}"
                if f"BY{tag}" in skip:
                    continue
                b.add(sid, f"BY{tag}", f"{sid} {label} GL-{GRID_X[i]} {GRID_Y[j]}-{GRID_Y[j + 1]}", "structure", "beam",
                      "y", [x - w, GY[j] + h, z0], [x + w, GY[j + 1] - h, z1])


# ---------------------------------------------------------------- risers

def risers(b: Building) -> None:
    for tag, y0, y1, depth, system, kind, service, start, top in RISERS:
        bottom = ST[start][3]
        for side in "WE":
            s = Side(b, start, side)
            s.add(f"R{tag}", f"Core {s.word} shaft {RISER_NAMES[tag]} ({start} to "
                  f"{'RF' if top > 21650 else 'L4'})", system, kind, "z",
                  SHAFT_FACE, SHAFT_FACE + depth, y0, y1, bottom, top, service)


# ---------------------------------------------------------------- office-type floor (G and L1-L4)

def floor_services(b: Building, sid: str, label: str, V: int, T: int) -> None:
    """Mains in the central bay from the shaft to the west (east) end, branches north and south into the bays.

    Layers (from the void bottom V): cable trays V+50..150, pipe branches from V+250, ducts V+500..850,
    pipe mains from V+650. Beams start at V+900 or higher."""
    TR0, PB0, DU0, PM0 = V + 50, V + 250, V + 500, V + 650
    F = SHAFT_FACE
    for side in "WE":
        s = Side(b, sid, side)
        w = s.word
        y = RISER_Y
        s.add("RA", f"{label} return air main RA-{sid}{side} 700x350 ({w})", "hvac", "duct", "x",
              1500, F, *y["RA"], DU0, DU0 + 350)
        s.add("SA", f"{label} supply air main SA-{sid}{side} 800x350 ({w})", "hvac", "duct", "x",
              1500, F, *y["SA"], DU0, DU0 + 350)
        mains = {  # tag: (x start, height, system, kind, service, name)
            "CHWF": (1000, 160, "hvac", "pipe", "chw", "chilled water flow main 150NB (insulated)"),
            "CHWR": (1000, 160, "hvac", "pipe", "chw", "chilled water return main 150NB (insulated)"),
            "LTHWF": (1000, 110, "hvac", "pipe", "lthw", "heating flow main 80NB (insulated)"),
            "LTHWR": (1000, 110, "hvac", "pipe", "lthw", "heating return main 80NB (insulated)"),
            "DCW": (8000, 100, "plumbing", "pipe", "dcw", "domestic cold water main 80NB"),
            "DHW": (8500, 100, "plumbing", "pipe", "dhw", "domestic hot water main 80NB"),
            "SPR": (1000, 114, "fire", "sprinkler_main", "spr", "sprinkler main 100NB"),
        }
        for tag, (x0, h, system, kind, service, name) in mains.items():
            s.add(tag, f"{label} {name} {tag}-{sid}{side} ({w})", system, kind, "x", x0, F, *y[tag],
                  PM0, PM0 + h, service)
        s.add("TRAY", f"{label} power cable tray main CT-{sid}{side} 450x100 ({w})", "electrical", "tray", "x",
              1500, F, *y["TRAY"], TR0, TR0 + 100)
        # drainage from the floor above: a WC/floor-drain connection drops from the slab, then runs to the stack
        y0, y1 = y["SVP"]
        s.add("DRN", f"{label} soil branch drain SD-{sid}{side} 150 dia (from floor above, {w})", "drainage",
              "gravity_pipe", "x", 9500, F, y0, y1, PM0, PM0 + 160, "soil")
        s.add("DRNV", f"{label} soil drop from floor above SDV-{sid}{side} 150 dia ({w})", "drainage",
              "gravity_pipe", "z", 9500, 9660, y0, y1, PM0 + 160, T, "soil")

        # pipe branches: a drop from the main down to branch level, then a run north or south into the bay
        def branch(tag, main, xc, north, end, kind_name):
            x0m, h, system, kind, service, _ = mains[main]
            m0, m1 = y[main]
            x0, x1 = xc - h // 2, xc - h // 2 + h
            s.add(f"{tag}V", f"{label} {kind_name} drop {tag}-{sid}{side}", system, kind, "z",
                  x0, x1, m0, m1, PB0 + h, PM0, service)
            ys = (m0, end) if north else (end, m1)
            return s.add(tag, f"{label} {kind_name} branch {tag}-{sid}{side} ({'north' if north else 'south'})",
                         system, kind, "y", x0, x1, *ys, PB0, PB0 + h, service)

        branch("CFN", "CHWF", 3400, True, 18800, "chilled water flow")
        branch("CRN", "CHWR", 3700, True, 18800, "chilled water return")
        branch("CFS", "CHWF", 6300, False, 1200, "chilled water flow")
        branch("CRS", "CHWR", 6600, False, 1200, "chilled water return")
        branch("HFN", "LTHWF", 4700, True, 19300, "heating flow")
        branch("HRN", "LTHWR", 5000, True, 19100, "heating return")
        s.add("HFP", f"{label} perimeter heating flow HFP-{sid}{side}", "hvac", "pipe", "x",
              4755, 7000, 19190, 19300, PB0, PB0 + 110, "lthw")
        s.add("HRP", f"{label} perimeter heating return HRP-{sid}{side}", "hvac", "pipe", "x",
              5055, 7000, 18990, 19100, PB0, PB0 + 110, "lthw")
        branch("SN1", "SPR", 5800, True, 18800, "sprinkler")
        branch("SN2", "SPR", 10200, True, 18800, "sprinkler")
        branch("SS1", "SPR", 2800, False, 1200, "sprinkler")
        branch("SS2", "SPR", 9800, False, 1200, "sprinkler")
        # duct branches (same level as the mains), with a 90-degree turn at the end of the supply branches
        sa0, sa1 = y["SA"]
        s.add("SA1", f"{label} supply air branch SA1-{sid}{side} 600x300 (north)", "hvac", "duct", "y",
              2200, 2800, sa1, 16450, DU0, DU0 + 300)
        s.add("SA1T", f"{label} supply air branch SA1T-{sid}{side} 500x300 (along the bay)", "hvac", "duct", "x",
              2800, 6000, 15950, 16450, DU0, DU0 + 300)
        s.add("SA2", f"{label} supply air branch SA2-{sid}{side} 600x300 (north)", "hvac", "duct", "y",
              8700, 9300, sa1, 14850, DU0, DU0 + 300)
        s.add("SA2T", f"{label} supply air branch SA2T-{sid}{side} 500x300 (along the bay)", "hvac", "duct", "x",
              6500, 8700, 14350, 14850, DU0, DU0 + 300)
        ra0, _ = y["RA"]
        s.add("RA1", f"{label} return air branch RA1-{sid}{side} 600x300 (south)", "hvac", "duct", "y",
              1700, 2300, 3500, ra0, DU0, DU0 + 300)
        s.add("RA2", f"{label} return air branch RA2-{sid}{side} 600x300 (south)", "hvac", "duct", "y",
              8700, 9300, 3500, ra0, DU0, DU0 + 300)
        t0, t1 = y["TRAY"]
        s.add("TRN", f"{label} cable tray branch CT-N-{sid}{side} 300x100", "electrical", "tray", "y",
              5300, 5600, t1, 18500, TR0, TR0 + 100)
        s.add("TRS", f"{label} cable tray branch CT-S-{sid}{side} 300x100", "electrical", "tray", "y",
              4000, 4300, 1500, t0, TR0, TR0 + 100)


def office_storey(b: Building, sid: str, label: str) -> None:
    _, _, E, V, T, _ = ST[sid]
    columns(b, sid, 500, E, T, "RC")
    beams(b, sid, 500, 200, T - 450, T, "steel beam UB 457x191",
          skip=("BY3B-C",))  # no beam on grid 3 inside the core
    floor_services(b, sid, label, V, T)


def ground_storey(b: Building) -> None:
    _, _, E, V, T, _ = ST["G"]
    columns(b, "G", 500, E, T, "RC")
    beams(b, "G", 500, 400, T - 600, T, "RC beam 400x600", skip=("BY3B-C",))
    floor_services(b, "G", "G", V, T)


# ---------------------------------------------------------------- basement car park

def basement(b: Building) -> None:
    sid = "B1"
    _, _, E, V, T, _ = ST[sid]
    columns(b, sid, 600, E, T, "RC")
    # deep one-way RC beams along x on every grid line, edge beams along y on the end walls
    beams(b, sid, 600, 400, -1150, T, "RC beam 400x750", y_dir=True, y_lines=[0, 30000])
    F = SHAFT_FACE
    y = RISER_Y
    for side in "WE":
        s = Side(b, sid, side)
        w = s.word
        # cable trays: power tray main from the riser, lighting trays across the bays under the beams
        t0, t1 = y["TRAY"]
        s.add("TRAY", f"B1 power cable tray main CT-B1{side} 450x60 ({w})", "electrical", "tray", "x",
              3000, F, t0, t1, -1580, -1520)
        for n, xc in ((1, 4000), (2, 9000)):
            s.add(f"LTN{n}", f"B1 lighting tray LT-N{n}-{side} 300x60 (north bay)", "electrical", "tray", "y",
                  xc - 150, xc + 150, t1, 19400, -1580, -1520)
            s.add(f"LTS{n}", f"B1 lighting tray LT-S{n}-{side} 300x60 (south bay)", "electrical", "tray", "y",
                  xc - 150, xc + 150, 600, t0, -1580, -1520)
        # sprinklers: main high in the central bay, drops to branches that pass under the beams
        s0, s1 = y["SPR"]
        s.add("SPR", f"B1 sprinkler main SM-B1{side} 100NB ({w})", "fire", "sprinkler_main", "x",
              1500, F, s0, s1, -800, -686, "spr")
        for tag, xc, north in (("SN", 6000, True), ("SS", 2000, False)):
            s.add(f"{tag}V", f"B1 sprinkler drop {tag}-B1{side}", "fire", "sprinkler_main", "z",
                  xc - 57, xc + 57, s0, s1, -1366, -800, "spr")
            ys = (s0, 19300) if north else (600, s1)
            s.add(tag, f"B1 sprinkler branch {tag}-B1{side} 100NB ({'north' if north else 'south'})", "fire",
                  "sprinkler_main", "y", xc - 57, xc + 57, *ys, -1480, -1366, "spr")
        # domestic water from the tank room
        for tag, x0, name, svc in (("DCW", 1500, "domestic cold water main 80NB", "dcw"),
                                   ("DHW", 2500, "domestic hot water main 80NB", "dhw")):
            s.add(tag, f"B1 {name} {tag}-B1{side} ({w})", "plumbing", "pipe", "x", x0, F, *y[tag], -800, -700, svc)
        # soil drain from the stack: high in the central bay, then out to the below-ground drainage
        d0, d1 = y["SVP"]
        if side == "W":
            s.add("SD", f"B1 soil drain SD-B1W 150 dia (from stack SVP-W)", "drainage", "gravity_pipe", "x",
                  2340, F, d0, d1, -1000, -840, "soil")
            s.add("SDN", f"B1 soil drain SD-B1W-N 150 dia (to the north manhole)", "drainage", "gravity_pipe", "y",
                  2340, 2500, d1, 14000, -1000, -840, "soil")
            s.add("SDD", f"B1 soil drain drop SDD-B1W to below-ground drainage", "drainage", "gravity_pipe", "z",
                  2340, 2500, 13840, 14000, V, -1000, "soil")
        else:
            s.add("SD", f"B1 soil drain SD-B1E 150 dia (from stack SVP-E)", "drainage", "gravity_pipe", "x",
                  2340, F, d0, d1, -1000, -840, "soil")
            s.add("SDD", f"B1 soil drain drop SDD-B1E to below-ground drainage", "drainage", "gravity_pipe", "z",
                  2340, 2500, d0, d1, V, -1000, "soil")
        # storm water drain from the rainwater stack
        r0, r1 = y["RWP"]
        s.add("SWD", f"B1 storm water drain SWD-B1{side} 225 dia ({w})", "drainage", "gravity_pipe", "x",
              3000, F, r0 - 10, r0 + 230, -1000, -760, "storm")
        s.add("SWDD", f"B1 storm water drop SWDD-B1{side} to below-ground drainage", "drainage", "gravity_pipe",
              "z", 3000, 3240, r0 - 10, r0 + 230, V, -1000, "storm")
        # fire hydrant ring main in the south bay
        s.add("HYD", f"B1 fire hydrant main FH-B1{side} 150NB ({w})", "fire", "sprinkler_main", "x",
              1168, 14000, 700, 868, -900, -732, "hyd")
        s.add("HYDN", f"B1 fire hydrant main FH-B1{side}-N 150NB (up the end wall)", "fire", "sprinkler_main", "y",
              1000, 1168, 700, 6800, -900, -732, "hyd")
        # jet-fan ventilation: supply in the south bay, exhaust in the north bay, between the beams
        s.add("SAD", f"B1 jet-fan supply air duct SAD-B1{side} 1000x500 ({w})", "hvac", "duct", "x",
              1800, 13500, 3000, 4000, -1100, -600)
        s.add("SADB", f"B1 supply air branch SAD-B1{side}-1 600x400", "hvac", "duct", "y",
              7900, 8500, 4000, 6800, -1000, -600)
        s.add("EAD", f"B1 car park exhaust duct EAD-B1{side} 1000x500 ({w})", "hvac", "duct", "x",
              1800, 13500, 16000, 17000, -1100, -600)
        s.add("EADB", f"B1 exhaust air branch EAD-B1{side}-1 600x400", "hvac", "duct", "y",
              7900, 8500, 17000, 19300, -1000, -600)


# ---------------------------------------------------------------- roof plant

def roof(b: Building) -> None:
    sid = "RF"
    _, _, E, V, T, _ = ST[sid]
    F = SHAFT_FACE
    y = RISER_Y
    for side in "WE":
        s = Side(b, sid, side)
        w = s.word
        for tag, name in (("SA", "supply air main SA-RF{0} 800x550 (to AHU-{0})"),
                          ("RA", "return air main RA-RF{0} 700x550 (from AHU-{0})")):
            s.add(tag, f"RF {name.format(side)} on steel frames", "hvac", "duct", "x", 5000, F, *y[tag], 23050, 23600)
        for tag, x0, h, svc, name in (("CHWF", 2000, 160, "chw", "chilled water flow header 150NB"),
                                      ("CHWR", 2000, 160, "chw", "chilled water return header 150NB"),
                                      ("LTHWF", 2500, 110, "lthw", "heating flow header 80NB"),
                                      ("LTHWR", 2500, 110, "lthw", "heating return header 80NB")):
            s.add(tag, f"RF {name} {tag}-RF{side} on plinths ({w})", "hvac", "pipe", "x", x0, F, *y[tag],
                  22300, 22300 + h, svc)
        t0, t1 = y["TRAY"]
        s.add("TRAY", f"RF plant power cable ladder CT-RF{side} 450x100 ({w})", "electrical", "tray", "x",
              4000, F, t0, t1, 22300, 22400)
        # condenser water between the chiller and the cooling tower
        s.add("CDF", f"RF condenser water flow CDW-F-RF{side} 200NB (from chiller)", "hvac", "pipe", "y",
              2000, 2250, 12500, 15000, 22300, 22550, "cdw")
        s.add("CDFT", f"RF condenser water flow CDW-F-RF{side}-T 200NB (to cooling tower)", "hvac", "pipe", "x",
              2250, 9000, 14750, 15000, 22300, 22550, "cdw")
        s.add("CDR", f"RF condenser water return CDW-R-RF{side} 200NB (to chiller)", "hvac", "pipe", "y",
              2400, 2650, 12500, 14600, 22300, 22550, "cdw")
        s.add("CDRT", f"RF condenser water return CDW-R-RF{side}-T 200NB (from cooling tower)", "hvac", "pipe", "x",
              2650, 9000, 14350, 14600, 22300, 22550, "cdw")
        # steel frames carrying the ducts: two beams on four posts
        for n, xc in ((1, 6500), (2, 9500)):
            s.add(f"FB{n}", f"RF duct support frame beam FB{n}-{side} (PFC 200)", "structure", "beam", "y",
                  xc - 100, xc + 100, 7800, 12200, 22800, 23000)
            for m, (p0, p1) in enumerate(((7800, 7950), (12050, 12200)), start=1):
                s.add(f"FP{n}{m}", f"RF duct support frame post FP{n}{m}-{side} (SHS 150)", "structure", "column", "z",
                      xc - 75, xc + 75, p0, p1, 22250, 22800)


# ---------------------------------------------------------------- architecture (context)

def architecture(b: Building) -> None:
    X0, Y0, X1, Y1 = -450, -450, W + 450, 20450   # outside of the envelope
    t = 200
    cx0, cy0, cx1, cy1 = CORE
    for sid, name, E, V, T, slab in STOREYS:
        if sid == "RF":
            b.ctx(sid, "roof", "Roof slab", [X0, Y0, E - slab], [X1, Y1, E])
            for nm, lo, hi in (("south", [X0, Y0, E], [X1, Y0 + t, E + 1100]),
                               ("north", [X0, Y1 - t, E], [X1, Y1, E + 1100]),
                               ("west", [X0, Y0 + t, E], [X0 + t, Y1 - t, E + 1100]),
                               ("east", [X1 - t, Y0 + t, E], [X1, Y1 - t, E + 1100])):
                b.ctx(sid, "wall", f"RF parapet {nm}", lo, hi)
            for side in "WE":
                s = Side(b, sid, side)
                for nm, (x0, x1, y0, y1) in (("chilled water", (1800, 11400, 8700, 9600)),
                                             ("condenser water", (1800, 9100, 12400, 15100))):
                    lo, hi = s.box(x0, x1, y0, y1, E, V)
                    b.ctx(sid, "slab", f"RF concrete plinth for {nm} pipes ({s.word})", lo, hi)
                lo, hi = s.box(2500, 5000, 10000, 12000, E, E + 2200)
                b.ctx(sid, "wall", f"RF air handling unit AHU-{side} casing", lo, hi)
                lo, hi = s.box(800, 3600, 11000, 12300, E, E + 1800)
                b.ctx(sid, "wall", f"RF chiller CH-{side} casing", lo, hi)
                lo, hi = s.box(9200, 11000, 13500, 16000, E, E + 2600)
                b.ctx(sid, "wall", f"RF cooling tower CT-{side} casing", lo, hi)
            b.ctx(sid, "wall", "Lift overrun and stair enclosure", [13150, cy0, E], [16850, cy1, E + 3000])
            continue
        top = T + slab if sid != "L4" else T  # walls run up to the next floor
        b.ctx(sid, "slab", f"{sid} floor slab", [X0, Y0, E - slab], [X1, Y1, E])
        if sid == "B1":
            for nm, lo, hi in (("south", [X0, Y0, E], [X1, Y0 + t + 100, T]),
                               ("north", [X0, Y1 - t - 100, E], [X1, Y1, T]),
                               ("west", [X0, Y0, E], [X0 + t + 100, Y1, T]),
                               ("east", [X1 - t - 100, Y0, E], [X1, Y1, T])):
                b.ctx(sid, "wall", f"B1 retaining wall {nm}", lo, hi)
            for n in range(4):  # car park ramp up to ground level, along the east end of the north bay
                x0 = 19000 + n * 2500
                b.ctx(sid, "slab", f"B1 car park ramp section {n + 1}",
                      [x0, 17800, E + n * 900], [x0 + 2500, 19700, E + n * 900 + 250])
        else:
            glass = "G shopfront glazing" if sid == "G" else f"{sid} curtain wall"
            for nm, lo, hi in (("south", [X0, Y0, E], [X1, Y0 + t, top]),
                               ("north", [X0, Y1 - t, E], [X1, Y1, top])):
                if sid == "G" and nm == "south":
                    for part, (a, c) in (("west", (X0, 13500)), ("east", (16500, X1))):
                        b.ctx(sid, "curtain_wall", f"{glass} {nm} {part}", [a, lo[1], E], [c, hi[1], top])
                    b.ctx(sid, "door", "G main entrance revolving door", [13600, Y0, E], [15000, Y0 + t, E + 2700])
                    b.ctx(sid, "door", "G main entrance pass door", [15100, Y0, E], [16400, Y0 + t, E + 2700])
                    b.ctx(sid, "curtain_wall", "G entrance glazing over doors", [13500, Y0, E + 2700],
                          [16500, Y0 + t, top])
                else:
                    b.ctx(sid, "curtain_wall", f"{glass} {nm}", lo, hi)
            for nm, (a, c) in (("west", (X0, X0 + t)), ("east", (X1 - t, X1))):
                b.ctx(sid, "wall", f"{sid} end wall {nm}", [a, Y0 + t, E], [c, Y1 - t, top])
                for n, (y0, y1) in enumerate(((1500, 5500), (14500, 18500)), start=1):
                    b.ctx(sid, "window", f"{sid} window {nm} {n}", [a, y0, E + 900], [c, y1, E + 2400])
        # core: four walls, lift shaft, stair
        ctop = T + slab if sid != "L4" else T
        for nm, lo, hi in (("south", [cx0, cy0, E], [cx1, cy0 + t, ctop]),
                           ("north", [cx0, cy1 - t, E], [cx1, cy1, ctop]),
                           ("west", [cx0, cy0 + t, E], [cx0 + t, cy1 - t, ctop]),
                           ("east", [cx1 - t, cy0 + t, E], [cx1, cy1 - t, ctop])):
            b.ctx(sid, "wall", f"{sid} core wall {nm}", lo, hi)
        b.ctx(sid, "wall", f"{sid} lift shaft wall west", [13150, cy0 + t, E], [13350, cy1 - t, ctop])
        b.ctx(sid, "wall", f"{sid} lift shaft wall east", [14800, cy0 + t, E], [15000, cy1 - t, ctop])
        b.ctx(sid, "wall", f"{sid} stair wall east", [16650, cy0 + t, E], [16850, cy1 - t, ctop])
        nxt = T + slab
        mid = E + (nxt - E) // 2
        b.ctx(sid, "stair", f"{sid} stair flight 1", [15100, cy0 + t, E], [16550, 9900, mid])
        b.ctx(sid, "stair", f"{sid} stair flight 2", [15100, 10100, mid], [16550, cy1 - t, nxt])
        if sid != "B1":
            b.ctx(sid, "door", f"{sid} lift doors", [13350, cy0, E], [14800, cy0 + t, E + 2400])


# ---------------------------------------------------------------- designed clashes

def _void(sid: str) -> tuple[int, int]:
    return ST[sid][3], ST[sid][4]


def fresh_air_through_beam(b: Building, sid: str, side: str) -> None:
    """A fresh air duct run high between the beams crosses a steel beam that allows web openings (fixable)."""
    V, T = _void(sid)
    s = Side(b, sid, side)
    beam = f"{sid}-BY{'2' if side == 'W' else '4'}C-D"
    b.get(beam)["openings"] = {"max_size_mm": 400, "zone": [13000, 19500]}
    b.get(beam)["name"] += " (web openings up to 400 mm allowed)"
    s.add("FA", f"{sid} fresh air duct FA-{sid}{side} 400x200 run high between the beams", "hvac", "duct", "x",
          5000, 10000, 17200, 17600, V + 1025, V + 1225)


def floor_drain_through_beam(b: Building, sid: str, side: str, openings: bool) -> None:
    """A floor drain from the floor above, hung at a fixed level under the slab, crosses a steel beam.

    Without web openings in that beam there is no verified fix (the drain keeps its fall and the beam cannot move)."""
    V, T = _void(sid)
    s = Side(b, sid, side)
    beam = b.get(f"{sid}-BY{'2' if side == 'W' else '4'}B-C")
    z0 = V + 1060 if openings else V + 1100
    if openings:
        beam["openings"] = {"max_size_mm": 150, "zone": [7800, 12200]}
        beam["name"] += " (web openings up to 150 mm allowed)"
    else:
        beam["name"] += " (fully stressed, no web openings)"
    s.add("FD", f"{sid} floor gully drain FD-{sid}{side} 100 dia (from floor above, fixed fall)", "drainage",
          "gravity_pipe", "x", 4000, 11200, 10300, 10410, z0, z0 + 110, "soil")
    s.add("FDV", f"{sid} floor gully drop FDV-{sid}{side} 100 dia (from floor above)", "drainage", "gravity_pipe",
          "z", 4000, 4110, 10300, 10410, z0 + 110, T, "soil")


def tea_point_water(b: Building, sid: str, side: str) -> None:
    """A cold water branch to the tea point dips low and passes 25 mm over the power tray main (needs 100 mm)."""
    V, T = _void(sid)
    s = Side(b, sid, side)
    y0, y1 = RISER_Y["DCW"]
    s.add("DCTV", f"{sid} cold water drop DCW-T-{sid}{side} 25NB (to tea point)", "plumbing", "pipe", "z",
          8750, 8850, y0, y1, V + 275, V + 650, "dcw")
    s.add("DCT", f"{sid} cold water branch DCW-T-{sid}{side} 25NB (to tea point)", "plumbing", "pipe", "y",
          8750, 8850, y0, 13000, V + 175, V + 275, "dcw")


def sprinkler_range(b: Building, sid: str, side: str) -> None:
    """A sprinkler range pipe rises off a branch and runs high, straight through a supply air branch (fixable)."""
    V, T = _void(sid)
    s = Side(b, sid, side)
    s.add("SRV", f"{sid} sprinkler rise SR-{sid}{side} 65NB", "fire", "sprinkler_main", "z",
          5743, 5857, 13462, 13538, V + 364, V + 700, "spr")
    s.add("SR", f"{sid} sprinkler range pipe SR-{sid}{side} 65NB (high level)", "fire", "sprinkler_main", "x",
          1900, 5857, 13462, 13538, V + 700, V + 776, "spr")


def trimmer_beam(b: Building, sid: str, side: str, depth: int, y0: int, y1: int) -> None:
    """A core trimmer beam cast across a riser at this floor: neither can move, so there is no verified fix."""
    V, T = _void(sid)
    s = Side(b, sid, side)
    s.add("TB", f"{sid} core trimmer beam TB-{sid}{side} 300x{depth} (lift lobby, no openings)", "structure", "beam",
          "x", 12000, 13150, y0, y1, T - depth, T)


def clashes(b: Building) -> None:
    """Deliberate clashes, a few per storey: a realistic mix, most with a verified fix, about one per storey without."""
    # B1: soil drain SD-B1W-N already falls into PT beam GL-C (no fix); three more
    b.move("B1-SADE", dz=-300)                                     # jet-fan duct hung low onto sprinkler branch
    b.get("B1-SADE")["name"] += " (hung low)"
    Side(b, "B1", "W").add("FAT", "B1 fire alarm cable tray FAT-B1W 150x50", "electrical", "tray", "x",
                           1500, 8000, 9300, 9450, -780, -730)     # 90 mm from the cold water main
    b.set_box("B1-SADBW", 1, hi=8000)                              # supply branch pushed through beam GL-B
    b.get("B1-SADBW")["name"] += " (extended to the ramp)"
    # G
    trimmer_beam(b, "G", "E", 600, 8100, 8400)                     # across return air riser RA-E (no fix)
    beam = b.get("G-BY4C-D")
    beam["openings"] = {"max_size_mm": 350, "zone": [13000, 19500]}
    beam["name"] += " (web openings up to 350 mm allowed)"
    Side(b, "G", "E").add("KEX", "G retail kitchen exhaust duct KEX-GE 300x250 (high level)", "hvac", "duct", "x",
                          4000, 9500, 17000, 17300, 4025, 4275)
    tea_point_water(b, "G", "E")
    sprinkler_range(b, "G", "W")
    # L1
    fresh_air_through_beam(b, "L1", "W")
    floor_drain_through_beam(b, "L1", "W", openings=False)
    tea_point_water(b, "L1", "E")
    sprinkler_range(b, "L1", "E")
    floor_drain_through_beam(b, "L1", "E", openings=True)
    # L2
    trimmer_beam(b, "L2", "W", 450, 11300, 11600)                  # across supply air riser SA-W (no fix)
    fresh_air_through_beam(b, "L2", "E")
    tea_point_water(b, "L2", "W")
    sprinkler_range(b, "L2", "W")
    # L3
    floor_drain_through_beam(b, "L3", "E", openings=False)
    fresh_air_through_beam(b, "L3", "W")
    tea_point_water(b, "L3", "E")
    floor_drain_through_beam(b, "L3", "W", openings=True)
    sprinkler_range(b, "L3", "W")
    # L4
    floor_drain_through_beam(b, "L4", "W", openings=False)
    sprinkler_range(b, "L4", "E")
    tea_point_water(b, "L4", "W")
    fresh_air_through_beam(b, "L4", "E")
    # RF
    b.move("RF-RAW", dz=-40)                                       # return air main set down onto its frames
    b.get("RF-RAW")["name"] = b.get("RF-RAW")["name"].replace("on steel frames", "on steel frames, no mounts")
    e = Side(b, "RF", "E")
    e.add("CD", "RF AHU-E condensate drain CD-RFE 50 dia (fixed fall to roof outlet)", "drainage", "gravity_pipe",
          "x", 4500, 8200, 10000, 10060, 22850, 22910, "soil")
    Side(b, "RF", "W").add("CCT", "RF chiller controls tray CCT-RFW 120x50", "electrical", "tray", "x",
                           3000, 9000, 8820, 8940, 22480, 22530)
    e.add("MU", "RF cooling tower make-up water MU-RFE 50NB", "plumbing", "pipe", "y",
          5940, 6000, 14650, 16000, 22400, 22460, "dcw")


def build() -> Building:
    b = Building()
    basement(b)
    ground_storey(b)
    for sid in ("L1", "L2", "L3", "L4"):
        office_storey(b, sid, sid)
    roof(b)
    risers(b)
    architecture(b)
    clashes(b)
    return b


def building_dict(b: Building) -> dict:
    return {
        "title": TITLE, "description": DESCRIPTION,
        "default_clearance_mm": 25, "clearance_rules": dict(RULES), "clash_settings": json.loads(json.dumps(SETTINGS)),
        "storeys": [{"id": sid, "name": name, "elevation": E, "void": {"bottom": V, "top": T}}
                    for sid, name, E, V, T, _ in STOREYS],
        "elements": b.elements,
        "context": b.context,
    }


# ---------------------------------------------------------------- per-storey check

def storey_scene(building: dict, sid: str) -> dict:
    """The storey's elements plus every riser (axis z) of another storey that passes through its void."""
    st = next(s for s in building["storeys"] if s["id"] == sid)
    v0, v1 = st["void"]["bottom"], st["void"]["top"]
    els = [e for e in building["elements"] if e["storey"] == sid or (
        e["axis"] == "z" and e["box"]["min"][2] < v1 and e["box"]["max"][2] > v0)]
    return {"id": f"X-{sid}", "title": f"{building['title']} {sid}", "void": st["void"],
            "default_clearance_mm": building["default_clearance_mm"], "clearance_rules": building["clearance_rules"],
            "clash_settings": building["clash_settings"], "elements": els}


def _fix_one(args):
    scene_dict, clash_id = args
    sys.path.insert(0, str(ROOT / "evals"))
    from solver import has_fix

    from luna.scene import scene_from_dict
    return clash_id, has_fix(scene_from_dict(scene_dict), clash_id)


def check(building: dict, solve: bool = True) -> list[tuple]:
    from concurrent.futures import ProcessPoolExecutor

    from luna import geometry
    from luna.scene import scene_from_dict

    rows, jobs = [], []
    for st in building["storeys"]:
        sd = storey_scene(building, st["id"])
        scene = scene_from_dict(sd)
        found = geometry.detect(scene)
        rows.append([st["id"], len(sd["elements"]), found, scene, {}])
        jobs += [((sd, c.id), st["id"]) for c in found]
    if solve and jobs:
        with ProcessPoolExecutor() as ex:
            results = list(ex.map(_fix_one, [j for j, _ in jobs]))
        for (clash_id, ok), (_, sid) in zip(results, jobs):
            next(r for r in rows if r[0] == sid)[4][clash_id] = ok
    print(f"{'storey':6} {'elements':>8} {'clashes':>7} {'fixable':>7}")
    for sid, n, found, scene, fix in rows:
        print(f"{sid:6} {n:8} {len(found):7} {sum(fix.values()) if solve else '-':>7}")
        for c in found:
            a, bb = scene.elements[c.a], scene.elements[c.b]
            mark = ("fix" if fix.get(c.id) else "NO FIX") if solve else ""
            print(f"    {c.id} {c.kind:9} gap {c.gap_mm:4} need {c.required_mm:3}  {c.a} ({a.name})  vs  "
                  f"{c.b} ({bb.name})  {mark}")
    total = sum(len(r[2]) for r in rows)
    print(f"total: {len(building['elements'])} elements, {len(building['context'])} context items, {total} clashes"
          + (f", {sum(sum(r[4].values()) for r in rows)} fixable" if solve else ""))
    return rows


def _ifc_module():
    spec = importlib.util.spec_from_file_location("make_sample_ifc", ROOT / "scripts" / "make_sample_ifc.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _make_reproducible(f) -> None:
    """Same bytes on every run: GlobalIds derived from the entity order, a fixed header time stamp."""
    import uuid

    import ifcopenshell.guid

    for n, entity in enumerate(f.by_type("IfcRoot")):
        entity.GlobalId = ifcopenshell.guid.compress(uuid.uuid5(uuid.NAMESPACE_URL, f"luna/northgate/{n}").hex)
    f.header.file_name.time_stamp = "2026-01-01T00:00:00"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Build the synthetic multi-storey sample building (JSON + IFC).")
    ap.add_argument("--check", action="store_true", help="print storey -> elements, clashes, fixable")
    ap.add_argument("--no-solve", action="store_true", help="with --check: skip the solver")
    ap.add_argument("--no-ifc", action="store_true", help="do not write the IFC file")
    args = ap.parse_args(argv)
    b = build()
    data = building_dict(b)
    OUT_JSON.write_text(json.dumps(data, indent=1) + "\n")
    print(f"wrote {OUT_JSON.relative_to(ROOT)}: {len(b.elements)} elements, {len(b.context)} context items")
    if not args.no_ifc:
        mod = _ifc_module()
        systems = {eid: IFC_SYSTEM[svc] for eid, svc in b.service.items()}
        f = mod.building_to_ifc(data, pipe_systems=systems)
        _make_reproducible(f)
        f.write(str(OUT_IFC))
        print(f"wrote {OUT_IFC.relative_to(ROOT)}: {len(f.by_type('IfcBuildingStorey'))} storeys")
    if args.check:
        check(data, solve=not args.no_solve)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
