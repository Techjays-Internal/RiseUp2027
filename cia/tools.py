"""Read-only tools. They find facts deterministically; the model only judges.

Safety: every path is resolved and must stay inside the projects folder, real .env files
are never read, and every result has the same shape: {"ok": bool, "data": ..., "error": str}.
"""

import json
import threading
import time
from pathlib import Path

from pydantic import BaseModel, TypeAdapter, ValidationError

from cia import config

TEXT_SUFFIXES = {".py", ".js", ".ts", ".jsx", ".tsx", ".json", ".yaml", ".yml", ".toml",
                 ".ini", ".cfg", ".txt", ".md", ".env.example", ".example", ".java", ".kt",
                 ".go", ".rb", ".php", ".cs", ".dart", ".swift", ".gradle", ".xml", ".sql"}
SKIP_DIRS = {"node_modules", ".git", ".venv", "venv", "__pycache__", "dist", "build"}
CONFIG_NAMES = {".env.example", "settings.py", "config.py"}
CONFIG_SUFFIXES = {".yaml", ".yml", ".toml", ".ini", ".cfg"}
MAX_HITS = 50
MAX_LINES = 200


class ToolError(Exception):
    """A tool was used wrongly; the message is shown to the model so it can correct itself."""
    pass


def _ok(data):
    return {"ok": True, "data": data, "error": None}


def _err(message):
    return {"ok": False, "data": None, "error": message}


def _projects_root() -> Path:
    return config.PROJECTS_DIR.resolve()


def _project_dir(project: str) -> Path:
    root = _projects_root()
    path = (root / project).resolve()
    if path.parent != root or not path.is_dir():
        known = ", ".join(sorted(p.name for p in root.iterdir() if p.is_dir()))
        raise ToolError(f"unknown project '{project}'. Known projects: {known}")
    return path


def _is_text(path: Path) -> bool:
    name = path.name
    if name == ".env":  # never read real secrets
        return False
    return name.endswith(".env.example") or path.suffix in TEXT_SUFFIXES


def _files(project_dir: Path):
    for path in sorted(project_dir.rglob("*")):
        if path.is_file() and not (SKIP_DIRS & set(path.parts)) and _is_text(path):
            yield path


def _rel(path: Path, project_dir: Path) -> str:
    return path.relative_to(project_dir).as_posix()


def _guess_stack(project_dir: Path) -> str:
    names = {p.name for p in project_dir.rglob("*") if p.is_file()}
    stack = []
    if "requirements.txt" in names or any(n.endswith(".py") for n in names):
        stack.append("python")
    if "package.json" in names:
        stack.append("node")
    return "+".join(stack) or "unknown"


# ---------------------------------------------------------------- tool functions

def list_projects():
    """List every project with its stack and readable files."""
    root = _projects_root()
    return _ok([
        {"name": p.name, "stack": _guess_stack(p), "files": [_rel(f, p) for f in _files(p)]}
        for p in sorted(root.iterdir()) if p.is_dir()
    ])


def search_code(project: str, text: str):
    """Case-insensitive literal search across all text files of one project."""
    if not text.strip():
        raise ToolError("search text must not be empty")
    project_dir = _project_dir(project)
    needle = text.lower()
    hits = []
    for path in _files(project_dir):
        for no, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            if needle in line.lower():
                hits.append({"file": _rel(path, project_dir), "line": no, "text": line.strip()})
                if len(hits) >= MAX_HITS:
                    return _ok({"hits": hits, "truncated": True})
    return _ok({"hits": hits, "truncated": False})


def read_file(project: str, path: str, start_line: int = 1):
    """Read up to 200 numbered lines of one project file, from start_line."""
    project_dir = _project_dir(project)
    target = (project_dir / path).resolve()
    if project_dir not in target.parents:
        raise ToolError("path must stay inside the project folder")
    if not target.is_file():
        files = ", ".join(_rel(f, project_dir) for f in _files(project_dir))
        raise ToolError(f"file '{path}' not found in {project}. Files: {files}")
    if not _is_text(target):
        raise ToolError("this file type is not readable (secrets and binaries are blocked)")
    lines = target.read_text(encoding="utf-8", errors="replace").splitlines()
    start = max(1, start_line)
    chunk = lines[start - 1:start - 1 + MAX_LINES]
    numbered = "\n".join(f"{start + i:4d} | {text}" for i, text in enumerate(chunk))
    return _ok({"file": _rel(target, project_dir), "total_lines": len(lines), "content": numbered})


def read_dependencies(project: str):
    """Dependencies and versions from requirements.txt and package.json."""
    project_dir = _project_dir(project)
    deps = {}
    req = project_dir / "requirements.txt"
    if req.is_file():
        for line in req.read_text(encoding="utf-8", errors="replace").splitlines():
            line = line.split("#")[0].strip()
            if line:
                name, _, version = line.partition("==")
                deps[name.strip()] = version.strip() or "unpinned"
    pkg = project_dir / "package.json"
    if pkg.is_file():
        try:
            data = json.loads(pkg.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise ToolError(f"package.json in {project} is not valid JSON (line {exc.lineno}: {exc.msg}); "
                            "read it with read_file to see the versions") from exc
        if not isinstance(data, dict):
            raise ToolError(f"package.json in {project} is not a JSON object; read it with read_file")
        for section in ("dependencies", "devDependencies"):
            section_deps = data.get(section) or {}
            if isinstance(section_deps, dict):
                deps.update(section_deps)
    return _ok(deps)


def read_config(project: str):
    """Config files of one project (.env.example, yaml, toml, json), never a real .env."""
    project_dir = _project_dir(project)
    out = {}
    for path in _files(project_dir):
        if path.name in CONFIG_NAMES or path.suffix in CONFIG_SUFFIXES or path.name.endswith(".env.example"):
            out[_rel(path, project_dir)] = path.read_text(encoding="utf-8", errors="replace")[:4000]
    return _ok(out)


# ---------------------------------------------------------------- registry + validation

class _NoArgs(BaseModel):
    pass


class _ProjectArg(BaseModel):
    project: str


class _SearchArgs(BaseModel):
    project: str
    text: str


class _ReadArgs(BaseModel):
    project: str
    path: str
    start_line: int = 1


TOOLS = {
    "list_projects": (list_projects, _NoArgs, "List all projects with their stack and files."),
    "search_code": (search_code, _SearchArgs,
                    "Case-insensitive literal text search in one project. Args: project, text."),
    "read_file": (read_file, _ReadArgs,
                  "Read a file (max 200 lines, numbered). Args: project, path, optional start_line."),
    "read_dependencies": (read_dependencies, _ProjectArg,
                          "Installed libraries and versions of one project. Args: project."),
    "read_config": (read_config, _ProjectArg,
                    "Config files of one project (.env.example, yaml, settings). Args: project."),
}


# ---------------------------------------------------------------- result validation
# Every tool result is checked before the agent uses it, so a tool that returns the wrong
# type (a bug, a bad plugin, a changed library) becomes a clear error instead of a crash.

class _Hit(BaseModel):
    file: str
    line: int
    text: str


class _SearchResult(BaseModel):
    hits: list[_Hit]
    truncated: bool = False


class _ProjectInfo(BaseModel):
    name: str
    stack: str = ""
    files: list[str]


class _FileResult(BaseModel):
    file: str
    total_lines: int
    content: str


_RESULT_SCHEMAS = {
    "list_projects": TypeAdapter(list[_ProjectInfo]),
    "search_code": TypeAdapter(_SearchResult),
    "read_file": TypeAdapter(_FileResult),
    "read_dependencies": TypeAdapter(dict[str, str]),
    "read_config": TypeAdapter(dict[str, str]),
}


def _check_result(name: str, result) -> dict:
    """Return the result if it has the right shape, otherwise an error result."""
    if not isinstance(result, dict) or not isinstance(result.get("ok"), bool):
        return _err(f"{name} returned a malformed result ({type(result).__name__}, expected a result "
                    "dict); treat this project as not fully scanned")
    if not result["ok"]:
        return {"ok": False, "data": None, "error": str(result.get("error") or f"{name} failed")}
    try:
        _RESULT_SCHEMAS[name].validate_python(result.get("data"))
    except ValidationError as exc:
        where = ".".join(str(x) for x in exc.errors()[0]["loc"]) or "data"
        return _err(f"{name} returned a malformed result ({where}: {exc.errors()[0]['msg']}); "
                    "treat this project as not fully scanned")
    return {"ok": True, "data": result["data"], "error": None}


def tool_descriptions() -> str:
    """Tool names, arguments and descriptions, formatted for the raw loop's prompt."""
    return "\n".join(f"- {name}: {desc}" for name, (_, _, desc) in TOOLS.items())


def call_tool(name: str, args: dict | None) -> dict:
    """Validate arguments against the tool's schema, run it, and always return a dict the
    model can act on (never a stack trace)."""
    if name not in TOOLS:
        return _err(f"unknown tool '{name}'. Available: {', '.join(TOOLS)}")
    if name in config.DISABLED_TOOLS:
        return _err(f"{name} is disabled in this run")
    fn, schema, _ = TOOLS[name]
    try:
        parsed = schema.model_validate(args or {})
    except ValidationError as exc:
        return _err(f"invalid arguments for {name}: {exc.errors()[0]['msg']} "
                    f"({'.'.join(str(x) for x in exc.errors()[0]['loc'])})")
    last = None
    for attempt in range(len(TOOL_RETRY_DELAYS_S) + 1):
        try:
            return _check_result(name, _run_with_timeout(fn, parsed.model_dump(), config.TOOL_TIMEOUT_S))
        except ToolError as exc:  # wrong use: retrying will not help, tell the model why
            return _err(str(exc))
        except TimeoutError:  # a hung tool is not retried: it would just hang again
            return _err(f"{name} timed out after {config.TOOL_TIMEOUT_S:g}s. Try a narrower call "
                        "(a more specific search text or another file), or flag this project for review.")
        except OSError as exc:  # file locked / briefly unavailable: wait and retry
            last = exc
            if attempt < len(TOOL_RETRY_DELAYS_S):
                time.sleep(TOOL_RETRY_DELAYS_S[attempt])
        except Exception as exc:  # unexpected failure: report it, don't crash the agent
            return _err(f"{name} failed: {type(exc).__name__}: {exc}")
    return _err(f"{name} failed after {len(TOOL_RETRY_DELAYS_S) + 1} attempts: "
                f"{type(last).__name__}: {last}")


# Waits before retrying a tool that hit a transient file-system error (exponential backoff,
# 3 retries, at most 6 s in total, so a briefly locked file has time to clear).
TOOL_RETRY_DELAYS_S = (0.5, 1.5, 4.0)


def _run_with_timeout(fn, kwargs: dict, timeout_s: float):
    """Run a tool in a daemon thread and stop waiting after timeout_s, so one stuck tool
    (for example a hung network drive) cannot freeze the whole run."""
    box = {}

    def target():
        try:
            box["result"] = fn(**kwargs)
        except BaseException as exc:  # handed back to the caller below
            box["error"] = exc

    worker = threading.Thread(target=target, daemon=True)
    worker.start()
    worker.join(timeout_s)
    if worker.is_alive():
        raise TimeoutError
    if "error" in box:
        raise box["error"]
    return box["result"]
