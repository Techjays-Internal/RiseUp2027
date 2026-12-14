"""Log adapter: turn whatever the operator has into one common format the agent can read.

Accepted input, in any combination (UI uploads, pasted text, or files on disk):
  .json   a step log (a list of steps, or {"steps": [...]}) or a run.json (status, final error)
  .csv    a step log with a header row (step, action, field, value, result, error_code, ...)
  .log / .txt / pasted text
          JSON lines, or key=value lines ("step=6 action=type field=dob value=08/05/1997 ...").
          Lines with no step structure are kept as text notes, not thrown away.
  .png / .jpg / .jpeg
          a screenshot, read locally with Tesseract. "step_06.png" (or "step 6") in the file name
          attaches it to step 6; otherwise it is kept as a screenshot of an unknown step.
  .zip    a run folder (or any mix of the above); every file inside goes through the same rules.

The result is written as an ordinary run folder (uploads/RUN-8NNN/: steps.json, run.json,
screenshots/, notes.json), so the agent and its tools work on it exactly as on a stored run.
Nothing here raises on bad input: a file that can't be used is skipped with a clear reason.
"""

import csv
import io
import json
import re
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image, UnidentifiedImageError

from . import config

TEXT_EXT = {".log", ".txt"}
IMAGE_EXT = {".png", ".jpg", ".jpeg"}
MAX_FILE_BYTES = 10 * 1024 * 1024      # per file
MAX_ZIP_FILES = 200
MAX_ZIP_TOTAL_BYTES = 50 * 1024 * 1024  # unpacked size of all files in a zip
STEP_FIELDS = ("step", "action", "field", "value", "result", "error_code", "message",
               "duration_ms", "timestamp")
STEP_IN_NAME = re.compile(r"step[\s_-]*0*(\d{1,2})", re.I)
KEY_VALUE = re.compile(r'(\w+)=("(?:[^"\\]|\\.)*"|\S+)')


@dataclass
class Adapted:
    steps: dict[int, dict] = field(default_factory=dict)      # step number -> step event
    screenshots: dict[int, bytes] = field(default_factory=dict)  # step number -> image bytes
    extra_images: list[tuple[str, bytes]] = field(default_factory=list)  # step unknown
    notes: list[dict] = field(default_factory=list)           # {"source", "text"}
    run_meta: dict = field(default_factory=dict)              # from a run.json, if given
    found: list[str] = field(default_factory=list)            # one line per file, for the summary
    skipped: list[str] = field(default_factory=list)          # "name: why"

    def summary(self) -> str:
        parts = list(self.found)
        if self.skipped:
            parts.append(f"{len(self.skipped)} file(s) skipped")
        return "; ".join(parts) if parts else "nothing usable was found"

    @property
    def usable(self) -> bool:
        return bool(self.steps or self.screenshots or self.extra_images or self.notes)


# ---------------- one value at a time ----------------

def _clean_step(raw: dict) -> dict | None:
    """Keep the known fields; None if it has no usable step number and action."""
    try:
        step = int(str(raw.get("step", "")).strip())
    except ValueError:
        return None
    action = str(raw.get("action") or "").strip()
    if not action or not 1 <= step <= 99:
        return None
    out = {k: raw.get(k) for k in STEP_FIELDS}
    out["step"], out["action"] = step, action
    for k, v in out.items():  # CSV and text give strings: empty means "not given"
        if isinstance(v, str):
            v = v.strip()
            out[k] = None if v in ("", "null", "None") else v
    value = out.get("value")
    if isinstance(value, str) and value.startswith("{"):  # e.g. the OCR step's {name, dob, ...}
        try:
            out["value"] = json.loads(value)
        except json.JSONDecodeError:
            pass
    return out


def _add_steps(a: Adapted, name: str, raws: list, kind: str) -> None:
    good = [s for s in (_clean_step(r) for r in raws if isinstance(r, dict)) if s]
    for s in good:
        a.steps[s["step"]] = s
    bad = len(raws) - len(good)
    a.found.append(f"{name}: {len(good)} step events ({kind})" +
                   (f", {bad} line(s) not understood" if bad else ""))


# ---------------- one file at a time ----------------

def _json_file(a: Adapted, name: str, text: str) -> None:
    try:
        data = json.loads(text)
    except json.JSONDecodeError as e:
        lines = [ln for ln in text.splitlines() if ln.strip()]
        if lines and all(ln.lstrip().startswith("{") for ln in lines):
            _text(a, name, text)  # JSON lines (one object per line)
        else:
            a.skipped.append(f"{name}: not valid JSON ({e.msg}, line {e.lineno})")
        return
    if isinstance(data, dict) and "final_error" in data and "steps" not in data:
        a.run_meta = {k: data.get(k) for k in ("run_id", "bot", "status", "final_error")}
        a.found.append(f"{name}: run summary (status {data.get('status')})")
        return
    steps = data.get("steps") if isinstance(data, dict) else data
    if not isinstance(steps, list):
        a.skipped.append(f"{name}: JSON, but not a step log (expected a list of steps)")
        return
    _add_steps(a, name, steps, "JSON step log")


def _csv_file(a: Adapted, name: str, text: str) -> None:
    rows = list(csv.DictReader(io.StringIO(text)))
    if not rows or "step" not in (rows[0].keys() if rows else []):
        a.skipped.append(f"{name}: CSV without a 'step' column")
        return
    _add_steps(a, name, rows, "CSV")


def _unquote(v: str) -> str:
    if len(v) >= 2 and v[0] == v[-1] == '"':
        return v[1:-1].replace('\\"', '"').replace("\\\\", "\\")
    return v


def _text(a: Adapted, name: str, text: str) -> None:
    """JSON lines or key=value lines become steps; anything else is kept as a text note."""
    raws, other = [], []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        if line.startswith("{"):
            try:
                raws.append(json.loads(line))
                continue
            except json.JSONDecodeError:
                pass
        pairs = {k.lower(): _unquote(v) for k, v in KEY_VALUE.findall(line)}
        if "step" in pairs and "action" in pairs:
            raws.append(pairs)
        else:
            other.append(line)
    if raws:
        _add_steps(a, name, raws, "log lines")
    if other:
        a.notes.append({"source": name, "text": "\n".join(other)[:5000]})
        a.found.append(f"{name}: {len(other)} free-text line(s) kept as notes")


def _image(a: Adapted, name: str, data: bytes) -> None:
    try:
        with Image.open(io.BytesIO(data)) as im:
            im.verify()
    except (UnidentifiedImageError, OSError):
        a.skipped.append(f"{name}: not a readable image")
        return
    m = STEP_IN_NAME.search(Path(name).stem)
    if m:
        a.screenshots[int(m.group(1))] = data
        a.found.append(f"{name}: screenshot of step {int(m.group(1))}")
    else:
        a.extra_images.append((name, data))
        a.found.append(f"{name}: screenshot (step unknown)")


def _zip(a: Adapted, name: str, data: bytes) -> None:
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile:
        a.skipped.append(f"{name}: not a valid zip file")
        return
    members = [m for m in z.infolist() if not m.is_dir() and not Path(m.filename).name.startswith(".")
               and "__MACOSX" not in m.filename]
    if len(members) > MAX_ZIP_FILES or sum(m.file_size for m in members) > MAX_ZIP_TOTAL_BYTES:
        a.skipped.append(f"{name}: zip too large (max {MAX_ZIP_FILES} files, "
                         f"{MAX_ZIP_TOTAL_BYTES // 2**20} MB unpacked)")
        return
    for m in members:  # only the bytes are used; nothing is extracted to disk by its own path
        add_file(a, Path(m.filename).name, z.read(m), from_zip=True)


def add_file(a: Adapted, name: str, data: bytes, from_zip: bool = False) -> None:
    """Add one file to `a` by its extension. Never raises on bad content."""
    name = Path(name).name or "unnamed"
    ext = Path(name).suffix.lower()
    if len(data) > MAX_FILE_BYTES:
        a.skipped.append(f"{name}: larger than {MAX_FILE_BYTES // 2**20} MB")
        return
    if ext in IMAGE_EXT:
        _image(a, name, data)
        return
    if ext == ".zip":
        if from_zip:
            a.skipped.append(f"{name}: zip inside a zip is not opened")
        else:
            _zip(a, name, data)
        return
    if ext not in TEXT_EXT | {".json", ".csv"}:
        a.skipped.append(f"{name}: unsupported file type '{ext or 'none'}' "
                         "(use .json, .csv, .log, .txt, .png, .jpg or .zip)")
        return
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        a.skipped.append(f"{name}: not a text file (can't read it as UTF-8)")
        return
    if not text.strip():
        a.skipped.append(f"{name}: empty")
        return
    {".json": _json_file, ".csv": _csv_file}.get(ext, _text)(a, name, text)


def adapt(files: list[tuple[str, bytes]], pasted_text: str = "") -> Adapted:
    """Read every file (name, bytes) and the pasted text into one Adapted input."""
    a = Adapted()
    for name, data in files:
        try:
            add_file(a, name, data)
        except Exception as e:  # a bug in a parser must not stop the other files
            a.skipped.append(f"{Path(name).name}: could not be read ({type(e).__name__})")
    if pasted_text.strip():
        _text(a, "pasted text", pasted_text)
    return a


# ---------------- writing it as a run folder ----------------

def _claim_upload_id() -> str:
    """Create uploads/RUN-8NNN/ for the next free number. Creating the folder is the claim, so
    two uploads at the same moment (two browser tabs) can't get the same ID."""
    config.UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
    used = [int(p.name[4:]) for p in config.UPLOADS_DIR.glob("RUN-8[0-9][0-9][0-9]")]
    for n in range(max(used, default=8000) + 1, 9000):
        try:
            (config.UPLOADS_DIR / f"RUN-{n}").mkdir()
            return f"RUN-{n}"
        except FileExistsError:
            continue
    raise OSError("uploads/ is full (RUN-8001..8999); delete old uploads.")


def save_as_run(a: Adapted) -> str:
    """Write the adapted input as uploads/RUN-8NNN/ and return the new run ID."""
    run_id = _claim_upload_id()
    path = config.UPLOADS_DIR / run_id
    (path / "screenshots").mkdir()
    steps = [a.steps[n] for n in sorted(a.steps)]
    for n, data in a.screenshots.items():
        shot = f"screenshots/step_{n:02d}.png"
        Image.open(io.BytesIO(data)).save(path / shot)
        if n in a.steps:
            a.steps[n]["screenshot"] = shot
        else:  # a screenshot for a step that isn't in the log: keep it as a step of its own
            steps.append({"step": n, "action": "unknown (screenshot only)", "result": None,
                          "screenshot": shot})
    steps.sort(key=lambda s: s["step"])
    notes = list(a.notes)
    for i, (name, data) in enumerate(a.extra_images, 1):
        shot = f"screenshots/extra_{i:02d}.png"
        Image.open(io.BytesIO(data)).save(path / shot)
        notes.append({"source": name, "image": shot})
    failed = [s for s in steps if s.get("result") == "error"]
    run = {"run_id": run_id, "bot": "uploaded by the operator", "status": "FAILED",
           "final_error": ({k: failed[-1].get(k) for k in ("step", "error_code", "message")}
                           if failed else None),
           "steps_logged": len(steps), "source": "upload"}
    if a.run_meta.get("final_error"):
        run["final_error"] = a.run_meta["final_error"]
    (path / "run.json").write_text(json.dumps(run, indent=2))
    (path / "steps.json").write_text(json.dumps(steps, indent=2, default=str))
    if notes:
        (path / "notes.json").write_text(json.dumps(notes, indent=2))
    return run_id
