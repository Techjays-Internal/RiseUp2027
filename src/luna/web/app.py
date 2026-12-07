"""A small local web UI for Luna: one FastAPI app that serves the React build (dist/) and a JSON API.

Luna suggests, the geometry code checks: every Apply is re-verified here with `geometry.verify` before the model in
memory changes. Applied fixes live only in this process; Reset reloads the scene file.

Until the React app has been built into dist/, the page falls back to the old static page in static/.
"""
from __future__ import annotations

import base64
import binascii
import json
import re
import threading
from dataclasses import asdict, is_dataclass
from datetime import datetime
from pathlib import Path

from urllib.parse import urlsplit

from fastapi import FastAPI, HTTPException, Request
from fastapi.exception_handlers import http_exception_handler
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.trustedhost import TrustedHostMiddleware
from pydantic import BaseModel

from .. import geometry, trace
from ..importers import ImportFailed, import_file
from ..scene import ROOT, Scene, list_scene_ids, list_upload_ids, load_scene, uploads_dir
from ..scene import scene_from_dict as load_scene_dict

STATIC = Path(__file__).parent / "static"
DIST = Path(__file__).parent / "dist"  # the React build: index.html + assets/
RUNS_DIR = trace.RUNS_DIR
EVALS_DIR = ROOT / "evals" / "results"
MODES = ("graph", "raw")
RUN_ID_RE = re.compile(r"^[A-Za-z0-9_.-]+$")
EVAL_NAME_RE = re.compile(r"^[A-Za-z0-9_-]{1,128}$")  # a results file stem: no dots, no slashes
STAMP_RE = re.compile(r"^(\d{8}-\d{6})-")  # run ids start with YYYYmmdd-HHMMSS (trace.new_run_id)
RESULT_SUFFIX = ".result.json"
MAX_LISTED_RUNS = 200
NO_PAGE_PREFIXES = ("api", "static", "assets")  # their 404s stay real 404s, never the page

LOCAL_HOSTS = ["127.0.0.1", "localhost"]
MAX_ACTIVE_RUNS = 2  # each run spends the user's Claude subscription through subAPI


class _DistAssets(StaticFiles):
    """StaticFiles for dist/assets, looked up on every request: the build can land after the server starts."""

    @property
    def all_directories(self) -> list[Path]:
        return [DIST / "assets"]

    @all_directories.setter
    def all_directories(self, _value) -> None:
        pass  # StaticFiles.__init__ sets it; the property above is the source of truth


app = FastAPI(title="Luna")
app.mount("/static", StaticFiles(directory=STATIC), name="static")
app.mount("/assets", _DistAssets(), name="assets")
# Local-only guard: reject other Host names (DNS rebinding) and cross-site POSTs from other origins.
app.add_middleware(TrustedHostMiddleware, allowed_hosts=LOCAL_HOSTS)


@app.middleware("http")
async def same_origin_writes(request: Request, call_next):
    origin = request.headers.get("origin")
    if request.method not in ("GET", "HEAD", "OPTIONS") and origin:
        if urlsplit(origin).hostname not in LOCAL_HOSTS:
            return JSONResponse({"detail": "cross-origin request refused"}, status_code=403)
    return await call_next(request)

_lock = threading.Lock()
_state: dict[str, dict] = {}  # scene id -> {"original": Scene, "scene": Scene, "applied": [...]}
_runs: dict[str, dict] = {}   # run id -> {"status": "running"|"done"|"error", "error": str|None, "result": dict|None}


class ApplyBody(BaseModel):
    clash_id: str
    edits: list[dict]
    title: str = ""


class PreviewBody(BaseModel):
    clash_id: str
    edits: list[dict]


class RunBody(BaseModel):
    scene: str
    request: str
    mode: str = "graph"


# ---------------------------------------------------------------- helpers

def _check_scene(scene_id: str) -> None:
    if scene_id not in list_scene_ids() and scene_id not in list_upload_ids():
        raise HTTPException(404, f"no scene {scene_id!r}")


def _entry(scene_id: str) -> dict:
    """The in-memory state of a scene, loaded from its file on first use. Call with _lock held."""
    _check_scene(scene_id)
    if scene_id not in _state:
        original = load_scene(scene_id)
        _state[scene_id] = {"original": original, "scene": original.copy(), "applied": [], "context": _context(scene_id)}
    return _state[scene_id]


def _context(scene_id: str) -> list:
    """Architecture around an uploaded model (walls, slabs, windows...) for the 3D view only; never checked for clashes."""
    if scene_id not in list_upload_ids():
        return []
    try:
        ctx = json.loads((uploads_dir() / f"{scene_id}.json").read_text()).get("context") or []
    except (OSError, ValueError):
        return []
    return [c for c in ctx if isinstance(c, dict) and isinstance(c.get("box"), dict)][:8000]


def _clashes(scene: Scene, original: Scene) -> list[dict]:
    """Clashes in the current state. Ids are the ones from the scene as loaded, so they match what the agent sees."""
    ids = {geometry.pair(c.a, c.b): c.id for c in geometry.detect(original)}
    out = []
    for n, c in enumerate(geometry.detect(scene), start=1):
        d = c.to_dict()
        d["id"] = ids.get(geometry.pair(c.a, c.b), f"N{n}")
        d["a_name"], d["b_name"] = scene.elements[c.a].name, scene.elements[c.b].name
        out.append(d)
    return out


def _view(st: dict, scene: Scene | None = None) -> dict:
    """The scene as the UI sees it: the current state, or `scene` (a preview) in the same shape."""
    s = st["scene"] if scene is None else scene
    return {**s.to_dict(), "clashes": _clashes(s, st["original"]), "applied": list(st["applied"]),
            "context": st.get("context", [])}


def _plain(value) -> dict | None:
    """Turn a RunResult (dataclass, pydantic model or dict) into plain JSON."""
    if value is None:
        return None
    if is_dataclass(value) and not isinstance(value, type):
        value = asdict(value)
    elif hasattr(value, "model_dump"):
        value = value.model_dump()
    elif not isinstance(value, dict):
        value = {"value": str(value)}
    return json.loads(json.dumps(value, default=str))


def _read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    steps = []
    for line in path.read_text().splitlines():
        try:
            steps.append(json.loads(line))
        except json.JSONDecodeError:
            pass  # a line still being written
    return steps


def _read_json(path: Path) -> dict | None:
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):  # ValueError covers bad JSON and bytes that are not UTF-8
        return None


def _mtime_iso(path: Path) -> str | None:
    try:
        return datetime.fromtimestamp(path.stat().st_mtime).isoformat(timespec="seconds")
    except OSError:
        return None


def _started(run_id: str, path: Path) -> str | None:
    """When a run started: the timestamp at the front of its id (local time), else the file's mtime."""
    m = STAMP_RE.match(run_id)
    if m:
        try:
            return datetime.strptime(m.group(1), "%Y%m%d-%H%M%S").isoformat()
        except ValueError:
            pass
    return _mtime_iso(path)


# ---------------------------------------------------------------- page

def _page() -> FileResponse:
    """The React build's page, or the old static page if the build is not there yet."""
    built = DIST / "index.html"
    page = built if built.is_file() else STATIC / "index.html"
    return FileResponse(page, headers={"Cache-Control": "no-cache"})


def _dist_file(url_path: str) -> Path | None:
    """A file at the top of the build (e.g. favicon.svg), never outside dist/."""
    base = DIST.resolve()
    target = (base / url_path.lstrip("/")).resolve()
    return target if target.is_relative_to(base) and target.is_file() else None


@app.get("/", include_in_schema=False)
def index() -> FileResponse:
    return _page()


@app.exception_handler(StarletteHTTPException)
async def page_fallback(request: Request, exc: StarletteHTTPException):
    """Client-side routes (/workspace, /runs/<id>, /evals) have no server route, so a GET that finds nothing gets the
    page. Paths under /api, /static and /assets keep their real JSON 404: a wrong API path never looks like a page."""
    first = request.url.path.lstrip("/").split("/", 1)[0]
    if exc.status_code == 404 and request.method == "GET" and first not in NO_PAGE_PREFIXES:
        found = _dist_file(request.url.path)
        return FileResponse(found) if found else _page()
    return await http_exception_handler(request, exc)


# ---------------------------------------------------------------- scenes

@app.get("/api/scenes")
def scenes() -> list[dict]:
    """Uploaded models first, then the test scenes the evals use."""
    out = []
    for sid in list_upload_ids():
        try:
            data = json.loads((uploads_dir() / f"{sid}.json").read_text())
            up = data.get("upload") or {}
            out.append({"id": sid, "title": data.get("title", sid), "description": data.get("description", ""),
                        "uploaded": True, "filename": up.get("filename"), "source": up.get("source"),
                        **({"building": data["building"]} if isinstance(data.get("building"), dict) else {})})
        except Exception as ex:
            out.append({"id": sid, "title": sid, "description": f"Could not load: {ex}", "uploaded": True, "filename": None})
    for sid in list_scene_ids():
        try:
            s = load_scene(sid)
            out.append({"id": s.id, "title": s.title, "description": s.description, "uploaded": False, "filename": None})
        except Exception as ex:  # one bad file should not hide the others
            out.append({"id": sid, "title": sid, "description": f"Could not load: {ex}", "uploaded": False, "filename": None})
    return out


# ---------------------------------------------------------------- uploads and samples

SAMPLES_DIR = ROOT / "samples"
SAMPLE_EXTS = {".csv", ".json", ".ifc", ".pdf"}
MAX_UPLOADS = 50


class UploadBody(BaseModel):
    filename: str
    content_base64: str


def _next_upload_number() -> int:
    nums = [int(m.group(1)) for i in list_upload_ids() if (m := re.match(r"^U(\d+)", i))]
    nums += [int(m.group(1)) for p in _buildings_dir().glob("U*.json") if (m := re.match(r"^U(\d+)", p.stem))]
    return max(nums, default=0) + 1


def _buildings_dir() -> Path:
    return uploads_dir() / "buildings"


def _store_upload(filename: str, data: bytes) -> dict:
    """Import the file, give it the next U id, keep it in the uploads folder and report what was found.
    A whole building (with storeys) becomes one scene per storey, U07-B1, U07-G, ..., plus a building record."""
    try:
        imp = import_file(filename, data)
    except ImportFailed as ex:
        raise HTTPException(400, str(ex)) from None
    except Exception as ex:  # a library failing on a strange file: say so, don't crash
        raise HTTPException(400, f"Could not read {Path(filename).name}: {type(ex).__name__}.") from None
    safe_name = Path(filename).name[:120]
    upload = {"filename": safe_name, "source": imp.source, "warnings": imp.warnings,
              "uploaded_at": datetime.now().isoformat(timespec="seconds")}
    with _lock:
        if len(list_upload_ids()) >= MAX_UPLOADS:
            raise HTTPException(409, f"There are already {MAX_UPLOADS} uploads. Remove some first.")
        uid = f"U{_next_upload_number():02d}"
        uploads_dir().mkdir(parents=True, exist_ok=True)
        if imp.scene.get("storeys"):
            return _store_building(uid, imp, upload)
        scene = {**imp.scene, "id": uid, "upload": upload}
        (uploads_dir() / f"{uid}.json").write_text(json.dumps(scene, indent=1))
        _state.pop(uid, None)
        s = load_scene(uid)
        clashes = geometry.detect(s)
    return {"id": uid, "title": s.title, "source": imp.source, "filename": safe_name,
            "elements": len(s.elements), "clashes": len(clashes), "warnings": imp.warnings}


def _store_building(uid: str, imp, upload: dict) -> dict:
    """One scene per storey; the building record lists them. Call with _lock held."""
    from ..importers.building import split_building
    title = imp.scene.get("title") or "Building"
    storeys, written = [], []
    try:
        for part in split_building(imp.scene):
            sid = f"{uid}-{part['storey']}"
            scene = {**part["scene"], "id": sid, "upload": upload,
                     "building": {"id": uid, "title": title, "storey": part["storey"], "storey_name": part["storey_name"]}}
            path = uploads_dir() / f"{sid}.json"
            path.write_text(json.dumps(scene, indent=1))
            written.append(path)
            _state.pop(sid, None)
            s = load_scene(sid)
            storeys.append({"id": part["storey"], "name": part["storey_name"], "scene_id": sid,
                            "elevation": part.get("elevation"), "void": {"bottom": s.void_bottom, "top": s.void_top},
                            "elements": len(s.elements), "clashes": len(geometry.detect(s))})
    except (KeyError, TypeError, ValueError) as ex:
        for path in written:
            path.unlink(missing_ok=True)
        raise HTTPException(400, f"Could not split the building into floors: {ex}") from None
    record = {"id": uid, "title": title, "description": imp.scene.get("description", ""), "upload": upload,
              "storeys": storeys}
    _buildings_dir().mkdir(parents=True, exist_ok=True)
    (_buildings_dir() / f"{uid}.json").write_text(json.dumps(record, indent=1))
    first = next((st for st in storeys if st["clashes"]), storeys[0])
    return {"id": first["scene_id"], "title": title, "source": imp.source, "filename": upload["filename"],
            "elements": sum(st["elements"] for st in storeys), "clashes": sum(st["clashes"] for st in storeys),
            "warnings": imp.warnings, "building": record}


def _building(uid: str) -> dict | None:
    if not re.fullmatch(r"U\d+", uid):
        return None
    try:
        return json.loads((_buildings_dir() / f"{uid}.json").read_text())
    except (OSError, ValueError):
        return None


@app.get("/api/buildings/{building_id}")
def building_detail(building_id: str) -> dict:
    record = _building(building_id)
    if record is None:
        raise HTTPException(404, f"no building {building_id!r}")
    with _lock:  # clash counts as they are now (fixes may have been applied)
        for st in record["storeys"]:
            if st["scene_id"] in list_upload_ids():
                st["clashes"] = len(_view(_entry(st["scene_id"]))["clashes"])
    return record


@app.post("/api/uploads")
def upload_model(body: UploadBody) -> dict:
    if len(body.content_base64) > 82_000_000:  # 60 MB as base64
        raise HTTPException(413, "The file is too big. IFC files can be up to 60 MB, PDF 20 MB, CSV and JSON 5 MB.")
    try:
        data = base64.b64decode(body.content_base64, validate=True)
    except (binascii.Error, ValueError):
        raise HTTPException(400, "The upload was not valid base64.") from None
    return _store_upload(body.filename, data)


@app.delete("/api/uploads/{scene_id}")
def delete_upload(scene_id: str) -> dict:
    """Remove an upload. A building id (U07), or any of its storeys, removes the whole building."""
    with _lock:
        m = re.match(r"^(U\d+)", scene_id)
        uid = m.group(1) if m else ""
        record = _building(uid) if uid else None
        if record is not None and (scene_id == uid or scene_id.startswith(uid + "-")):
            for st in record["storeys"]:
                (uploads_dir() / f"{st['scene_id']}.json").unlink(missing_ok=True)
                _state.pop(st["scene_id"], None)
            (_buildings_dir() / f"{uid}.json").unlink(missing_ok=True)
            return {"ok": True}
        if scene_id not in list_upload_ids():
            raise HTTPException(404, f"no upload {scene_id!r}")
        (uploads_dir() / f"{scene_id}.json").unlink()
        _state.pop(scene_id, None)
    return {"ok": True}


def _sample_index() -> dict[str, dict]:
    try:
        entries = json.loads((SAMPLES_DIR / "index.json").read_text())
    except (OSError, ValueError):
        entries = []
    return {e["name"]: e for e in entries if isinstance(e, dict) and "name" in e}


def _sample_path(name: str) -> Path:
    p = SAMPLES_DIR / name
    if "/" in name or "\\" in name or p.suffix.lower() not in SAMPLE_EXTS or not p.is_file():
        raise HTTPException(404, f"no sample {name!r}")
    return p


@app.get("/api/samples")
def samples() -> list[dict]:
    index = _sample_index()
    files = sorted(p for p in SAMPLES_DIR.glob("*") if p.suffix.lower() in SAMPLE_EXTS and p.name != "index.json") \
        if SAMPLES_DIR.is_dir() else []
    order = {name: i for i, name in enumerate(index)}
    files.sort(key=lambda p: (order.get(p.name, len(order)), p.name))
    out = []
    for p in files:
        meta = index.get(p.name, {})
        out.append({"name": p.name, "title": meta.get("title", p.stem.replace("-", " ").capitalize()),
                    "description": meta.get("description", ""), "source": p.suffix.lower().lstrip("."),
                    "size": p.stat().st_size})
    return out


@app.get("/api/samples/{name}")
def sample_file(name: str) -> FileResponse:
    p = _sample_path(name)
    return FileResponse(p, filename=p.name)


@app.get("/api/samples/{name}/scene")
def sample_scene(name: str) -> dict:
    """A sample file imported for viewing only (nothing stored): the scene, its clashes and building context."""
    p = _sample_path(name)
    try:
        imp = import_file(p.name, p.read_bytes())
    except ImportFailed as ex:
        raise HTTPException(400, str(ex)) from None
    scene, extra = imp.scene, {}
    if scene.get("storeys"):  # a whole building: show its first storey with clashes, with the rest as context
        from ..importers.building import split_building
        parts = split_building(scene)
        found = [(part, load_scene_dict(part["scene"])) for part in parts]
        counts = [len(geometry.detect(s)) for _, s in found]
        pick = next((i for i, n in enumerate(counts) if n), 0)
        scene = parts[pick]["scene"]
        extra = {"building": {"id": p.stem, "title": imp.scene.get("title") or p.stem, "storey": parts[pick]["storey"],
                              "storey_name": parts[pick]["storey_name"],
                              "storeys": [{"id": part["storey"], "name": part["storey_name"],
                                           "elevation": part.get("elevation"),
                                           "void": {"bottom": s.void_bottom, "top": s.void_top},
                                           "elements": len(s.elements), "clashes": n}
                                          for (part, s), n in zip(found, counts)]}}
    s = load_scene_dict({**scene, "id": p.stem})
    clashes = [{**c.to_dict(), "a_name": s.elements[c.a].name, "b_name": s.elements[c.b].name} for c in geometry.detect(s)]
    return {**s.to_dict(), "clashes": clashes, "applied": [], "context": scene.get("context", []),
            "sample": p.name, **extra}


@app.post("/api/samples/{name}/open")
def open_sample(name: str) -> dict:
    p = _sample_path(name)
    return _store_upload(p.name, p.read_bytes())


@app.get("/api/scenes/{scene_id}")
def scene_detail(scene_id: str) -> dict:
    with _lock:
        return _view(_entry(scene_id))


@app.post("/api/scenes/{scene_id}/reset")
def reset_scene(scene_id: str) -> dict:
    with _lock:
        _check_scene(scene_id)
        _state.pop(scene_id, None)
        return _view(_entry(scene_id))


@app.post("/api/scenes/{scene_id}/apply")
def apply_fix(scene_id: str, body: ApplyBody) -> dict:
    """Re-verify the edits on the current state; apply them only if the geometry check passes."""
    with _lock:
        st = _entry(scene_id)
        c = geometry.clash_by_id(st["original"], body.clash_id)
        if c is None:
            raise HTTPException(404, f"no clash {body.clash_id!r} in {scene_id}")
        if geometry.check_pair(st["scene"], c.a, c.b) is None:
            raise HTTPException(409, {"message": f"{c.id} is already clear in the current model. Reset to start again."})
        result = geometry.verify(st["scene"], c.a, c.b, body.edits)
        if not result["ok"]:
            raise HTTPException(409, {"message": "Not applied: the geometry check failed.", "verify": result})
        new_scene, violations, _ = geometry.apply_edits(st["scene"], body.edits)
        if violations:  # verify passed, so this should not happen; refuse rather than half-apply
            raise HTTPException(409, {"message": "Not applied: the edits break a rule.", "violations": violations})
        st.setdefault("history", []).append(st["scene"])
        st["scene"] = new_scene
        st["applied"].append({"clash_id": c.id, "title": body.title, "edits": body.edits})
        return {**_view(st), "verify": result}


@app.post("/api/scenes/{scene_id}/undo")
def undo_fix(scene_id: str) -> dict:
    """Take back the last applied fix."""
    with _lock:
        st = _entry(scene_id)
        if not st.get("history"):
            raise HTTPException(409, {"message": "Nothing to undo."})
        st["scene"] = st["history"].pop()
        st["applied"].pop()
        return _view(st)


@app.get("/api/scenes/{scene_id}/export")
def export_scene(scene_id: str) -> JSONResponse:
    """The current state of the scene (with applied fixes) as a downloadable JSON file."""
    with _lock:
        data = _entry(scene_id)["scene"].to_dict()
    return JSONResponse(data, headers={"Content-Disposition": f'attachment; filename="{scene_id}-edited.json"'})


@app.post("/api/scenes/{scene_id}/preview")
def preview_fix(scene_id: str, body: PreviewBody) -> dict:
    """What the edits would do to the current state, for a 3D preview. Nothing is stored. Edits that fail the check
    still get a 200: verify.ok is false and the scene shows the edits as far as apply_edits got."""
    with _lock:
        st = _entry(scene_id)
        c = geometry.clash_by_id(st["original"], body.clash_id)
        if c is None:
            raise HTTPException(404, f"no clash {body.clash_id!r} in {scene_id}")
        current = st["scene"]
        result = geometry.verify(current, c.a, c.b, body.edits)
        edited, _, _ = geometry.apply_edits(current, body.edits)
        changed = sorted(el_id for el_id, el in edited.elements.items()
                         if el_id not in current.elements or el.box != current.elements[el_id].box)
        return {"scene": _view(st, edited), "verify": result, "changed": changed}


# ---------------------------------------------------------------- agent runs

def _run(run_agent, run_id: str, scene_id: str, request: str, mode: str) -> None:
    try:
        res = run_agent(scene_id, request, mode=mode, echo=False, run_id=run_id)
        info = {"status": "done", "error": None, "result": _plain(res)}
    except Exception as ex:
        info = {"status": "error", "error": f"{type(ex).__name__}: {ex}", "result": None}
    with _lock:
        _runs[run_id] = {**_runs.get(run_id, {}), **info}  # keep scene, mode and request for /api/runs


@app.post("/api/runs")
def start_run(body: RunBody) -> dict:
    _check_scene(body.scene)
    if body.mode not in MODES:
        raise HTTPException(400, f"mode must be one of {', '.join(MODES)}")
    request = body.request.strip()
    if not request:
        raise HTTPException(400, "request is empty")
    try:
        from ..runner import run_agent  # lazy: pulls in the LLM stack only when a run starts
    except ImportError as ex:
        raise HTTPException(503, f"the agent runner is not available: {ex}")
    run_id = trace.new_run_id(body.scene, body.mode)
    with _lock:
        if sum(1 for r in _runs.values() if r.get("status") == "running") >= MAX_ACTIVE_RUNS:
            raise HTTPException(429, f"at most {MAX_ACTIVE_RUNS} runs at once; wait for one to finish")
        _runs[run_id] = {"status": "running", "error": None, "result": None,
                         "scene": body.scene, "mode": body.mode, "request": request}
    threading.Thread(target=_run, args=(run_agent, run_id, body.scene, request, body.mode), daemon=True).start()
    return {"run_id": run_id}


def _run_summary(run_id: str, result: dict, path: Path) -> dict:
    """One row of /api/runs from a result file (RunResult.to_dict())."""
    return {"run_id": run_id, "scene": result.get("scene_id"), "mode": result.get("mode"),
            "request": result.get("request"), "verdict": result.get("verdict"),
            "status": "error" if result.get("error") else "done", "steps": result.get("steps"),
            "input_tokens": result.get("input_tokens"), "output_tokens": result.get("output_tokens"),
            "latency_ms": result.get("latency_ms"), "started": _started(run_id, path)}


def _live_summary(run_id: str, info: dict) -> dict:
    """One row of /api/runs for a run this process started that has no result file yet. Numbers so far come
    from its trace."""
    trace_path = RUNS_DIR / f"{run_id}.jsonl"
    calls = [s for s in _read_jsonl(trace_path) if isinstance(s, dict) and s.get("type") == "model_call"]
    result = info.get("result") if isinstance(info.get("result"), dict) else {}
    return {"run_id": run_id, "scene": info.get("scene"), "mode": info.get("mode"), "request": info.get("request"),
            "verdict": result.get("verdict"), "status": info.get("status"), "steps": len(calls),
            "input_tokens": sum(c.get("input_tokens") or 0 for c in calls),
            "output_tokens": sum(c.get("output_tokens") or 0 for c in calls),
            "latency_ms": result.get("latency_ms"), "started": _started(run_id, trace_path)}


@app.get("/api/runs")
def list_runs() -> list[dict]:
    """Newest first, at most MAX_LISTED_RUNS: every run with a result file, plus runs this process started that have
    none yet. Traces with no result file (oracle and spike runs, crashed processes) are left out; bad files are
    skipped."""
    rows: dict[str, dict] = {}
    for path in RUNS_DIR.glob(f"*{RESULT_SUFFIX}"):
        run_id = path.name.removesuffix(RESULT_SUFFIX)
        result = _read_json(path)
        if RUN_ID_RE.match(run_id) and isinstance(result, dict):
            rows[run_id] = _run_summary(run_id, result, path)
    with _lock:
        live = {run_id: dict(info) for run_id, info in _runs.items() if run_id not in rows}
    for run_id, info in live.items():
        rows[run_id] = _live_summary(run_id, info)
    newest_first = sorted(rows.values(), key=lambda r: (r["started"] or "", r["run_id"]), reverse=True)
    return newest_first[:MAX_LISTED_RUNS]


@app.get("/api/runs/{run_id}")
def get_run(run_id: str) -> dict:
    if not RUN_ID_RE.match(run_id):
        raise HTTPException(404, "no such run")
    trace_path = RUNS_DIR / f"{run_id}.jsonl"
    with _lock:
        info = dict(_runs.get(run_id) or {})
    if not info and not trace_path.exists():
        raise HTTPException(404, "no such run")
    steps = _read_jsonl(trace_path)
    result = _read_json(RUNS_DIR / f"{run_id}.result.json") or info.get("result")
    status = info.get("status")
    if status is None:  # not started by this process (e.g. after a restart): judge by its files
        status = "done" if result or any(s.get("type") == "run_end" for s in steps) else "running"
    return {"run_id": run_id, "status": status, "error": info.get("error"), "steps": steps, "result": result}


# ---------------------------------------------------------------- eval results

def _eval_summary(path: Path) -> dict | None:
    """One row of /api/evals from evals/results/<name>.json, or None if the file is not a results file."""
    report = _read_json(path)
    if not isinstance(report, dict) or not isinstance(report.get("summary"), dict):
        return None
    s = report["summary"]
    mean_ms = s.get("mean_latency_ms")
    return {"name": path.stem, "mode": report.get("mode"), "pass": s.get("passed"), "total": s.get("cases"),
            "pass_rate": s.get("pass_rate"), "total_input_tokens": s.get("input_tokens"),
            "total_output_tokens": s.get("output_tokens"),
            "mean_latency_s": round(mean_ms / 1000, 3) if isinstance(mean_ms, (int, float)) else None,
            "mean_steps": s.get("mean_steps"), "created": report.get("started") or _mtime_iso(path)}


@app.get("/api/evals")
def list_evals() -> list[dict]:
    """Newest first: the summary of each eval run in evals/results. Bad files are skipped."""
    rows = [row for path in EVALS_DIR.glob("*.json")
            if EVAL_NAME_RE.match(path.stem) and (row := _eval_summary(path))]
    return sorted(rows, key=lambda r: (str(r["created"] or ""), r["name"]), reverse=True)


@app.get("/api/evals/{name}")
def get_eval(name: str) -> JSONResponse:
    """The whole results file. The name is a strict file stem, so it cannot leave evals/results."""
    path = EVALS_DIR / f"{name}.json"
    if not EVAL_NAME_RE.match(name) or not path.is_file():
        raise HTTPException(404, "no such eval result")
    report = _read_json(path)
    if report is None:
        raise HTTPException(500, f"could not read {name}.json")
    return JSONResponse(report)


def serve(host: str = "127.0.0.1", port: int = 8000) -> None:
    import uvicorn

    print(f"Luna web UI: http://{host}:{port}  (Ctrl+C to stop)", flush=True)
    uvicorn.run(app, host=host, port=port, log_level="warning")
