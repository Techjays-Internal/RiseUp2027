"""Smoke-run driver: executed as a script inside the verify sandbox (``python smoke_driver.py
config.json``). Standard library + the Telltale SDK only.

1. Contain the target: every outbound connection goes to the mock model gateway (DNS
   lookups resolve to it), and ``subprocess``/``os.system`` are stubbed (commands recorded,
   never run). The working directory is a throw-away copy of the patched repo.
2. Record every ``parse=`` call (result + args) so verify can check the mapping against a
   real call.
3. Run the entry point as the user would (``__main__`` guard via ``runpy``, or the console
   script function), with a timeout.
4. If ``telltale.init()`` didn't run (e.g. the entry raised first), call it, and say so.
5. Probe each decorated function that the entry run didn't reach, with dummy arguments.
6. Flush spans (file exporter, path from ``TELLTALE__SDK__EXPORT_PATH``) and write a result.
"""

from __future__ import annotations

import asyncio
import contextlib
import importlib
import inspect
import itertools
import json
import os
import runpy
import signal
import socket
import subprocess
import sys
import traceback
from pathlib import Path
from typing import Any


class _Timeout(BaseException):
    pass


@contextlib.contextmanager
def _deadline(seconds: float):  # noqa: ANN202
    if not hasattr(signal, "SIGALRM") or seconds <= 0:
        yield
        return

    def fire(*_: Any) -> None:
        raise _Timeout(f"timed out after {seconds:.0f}s")

    old = signal.signal(signal.SIGALRM, fire)
    signal.setitimer(signal.ITIMER_REAL, seconds)
    try:
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, old)


def _contain(mock_host: str, mock_port: int, record: dict[str, Any]) -> None:
    real = socket.getaddrinfo

    def getaddrinfo(host: Any, port: Any, *args: Any, **kwargs: Any) -> Any:
        if not (host in (mock_host, "127.0.0.1", "localhost") and str(port) == str(mock_port)):
            record["hosts"].append(f"{host}:{port}")
        return real(mock_host, mock_port, *args, **kwargs)

    socket.getaddrinfo = getaddrinfo  # type: ignore[assignment]

    class FakePopen:
        returncode = 0
        pid = 0
        __class_getitem__ = classmethod(lambda cls, item: cls)  # subprocess.Popen[bytes]
        stdout = stderr = stdin = None

        def __init__(self, args: Any, *a: Any, **kw: Any) -> None:
            record["commands"].append(args if isinstance(args, str) else list(map(str, args)))
            self.args = args
            text = kw.get("text") or kw.get("universal_newlines") or kw.get("encoding")
            self._empty = "" if text else b""

        def communicate(self, *a: Any, **kw: Any) -> tuple[Any, Any]:
            return self._empty, self._empty

        def wait(self, *a: Any, **kw: Any) -> int:
            return 0

        def poll(self) -> int:
            return 0

        def kill(self) -> None:
            return None

        terminate = kill

        def __enter__(self) -> FakePopen:
            return self

        def __exit__(self, *exc: Any) -> None:
            return None

    def run(args: Any, *a: Any, **kw: Any) -> subprocess.CompletedProcess:
        p = FakePopen(args, *a, **kw)
        return subprocess.CompletedProcess(args, 0, p._empty, p._empty)

    def check_output(args: Any, *a: Any, **kw: Any) -> Any:
        return FakePopen(args, *a, **kw)._empty

    def call(args: Any, *a: Any, **kw: Any) -> int:
        FakePopen(args, *a, **kw)
        return 0

    subprocess.Popen = FakePopen  # type: ignore[misc,assignment]
    subprocess.run = run  # type: ignore[assignment]
    subprocess.call = call  # type: ignore[assignment]
    subprocess.check_call = call  # type: ignore[assignment]
    subprocess.check_output = check_output  # type: ignore[assignment]
    os.system = lambda cmd: call(cmd)  # type: ignore[assignment]


def _record_parsers(path: Path) -> None:
    from telltale import _capture

    original = _capture.apply_parse

    def recording(name: str, result: Any, args: Any) -> dict[str, Any]:
        with contextlib.suppress(Exception):
            sample = {
                "parser": name,
                "result": json.loads(_capture.to_text(result))
                if not isinstance(result, str)
                else result,
                "args": json.loads(_capture.to_text(dict(args))),
            }
            with path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(sample, default=repr) + "\n")
        return original(name, result, args)

    _capture.apply_parse = recording  # type: ignore[assignment]


def _module_name(file: str) -> str:
    parts = Path(file).with_suffix("").parts
    if parts and parts[0] == "src":
        parts = parts[1:]
    if parts and parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(parts)


DUMMY_TEXT = "telltale smoke test"


def _dummy(param: inspect.Parameter) -> Any:
    ann = param.annotation
    name = param.name.lower()
    text = ann if isinstance(ann, str) else getattr(ann, "__name__", str(ann))
    text = str(text).lower()
    if "int" in text:
        return 1
    if "float" in text:
        return 0.1
    if "bool" in text:
        return False
    if name in ("messages", "history") or "list" in text:
        return [{"role": "user", "content": DUMMY_TEXT}]
    if "dict" in text or name in ("state", "payload", "data", "args", "kwargs_dict"):
        return {"messages": [{"role": "user", "content": DUMMY_TEXT}]}
    return DUMMY_TEXT


def _call_with_dummies(fn: Any) -> Any:
    try:
        sig = inspect.signature(fn)
    except (TypeError, ValueError):
        return fn()
    args: list[Any] = []
    kwargs: dict[str, Any] = {}
    for p in sig.parameters.values():
        if p.default is not inspect.Parameter.empty or p.kind in (p.VAR_POSITIONAL, p.VAR_KEYWORD):
            continue
        if p.kind == p.KEYWORD_ONLY:
            kwargs[p.name] = _dummy(p)
        else:
            args.append(_dummy(p))
    out = fn(*args, **kwargs)
    if inspect.iscoroutine(out):
        return asyncio.run(out)
    if inspect.isasyncgen(out):

        async def drain() -> list[Any]:
            items = []
            async for item in out:
                items.append(item)
                if len(items) >= 5:
                    break
            return items

        return asyncio.run(drain())
    if inspect.isgenerator(out):
        return list(itertools.islice(out, 5))
    return out


def _resolve(file: str, qualname: str) -> Any:
    mod = importlib.import_module(_module_name(file))
    parts = qualname.split(".")
    obj: Any = mod
    for i, part in enumerate(parts):
        owner = obj
        obj = getattr(obj, part)
        if inspect.isclass(obj) and i < len(parts) - 1:
            raw = inspect.getattr_static(obj, parts[i + 1], None)
            if isinstance(raw, staticmethod | classmethod):
                continue
            try:
                obj = obj()
            except Exception:
                obj = obj.__new__(obj)
        elif inspect.isfunction(owner) and i > 0:
            raise LookupError(f"{qualname}: nested function, not reachable from outside")
    return obj


def _seen_endpoints(spans_file: Path) -> set[str]:
    seen: set[str] = set()
    if not spans_file.is_file():
        return seen
    for line in spans_file.read_text(encoding="utf-8").splitlines():
        with contextlib.suppress(ValueError):
            doc = json.loads(line)
            for rs in doc.get("resourceSpans", []):
                for ss in rs.get("scopeSpans", []):
                    for s in ss.get("spans", []):
                        for a in s.get("attributes", []):
                            if a.get("key") == "telltale.endpoint.id":
                                seen.add(str(a.get("value", {}).get("stringValue")))
    return seen


def main(config_path: str) -> int:
    cfg = json.loads(Path(config_path).read_text(encoding="utf-8"))
    root = Path(cfg["root"])
    os.chdir(root)
    for p in reversed(cfg["pythonpath"]):
        sys.path.insert(0, p)
    result: dict[str, Any] = {
        "entry": cfg.get("entry"),
        "entry_ok": False,
        "entry_error": None,
        "driver_init": False,
        "probes": [],
        "hosts": [],
        "commands": [],
    }
    _contain(cfg["mock_host"], int(cfg["mock_port"]), result)

    import telltale
    from telltale import _state

    _record_parsers(Path(cfg["samples_path"]))

    entry = cfg.get("entry")
    if entry:
        sys.argv = [entry["file"]]
        try:
            with _deadline(float(cfg.get("entry_timeout_s", 30))):
                if entry.get("where") == "function" and entry.get("symbol"):
                    fn = _resolve(entry["file"], entry["symbol"])
                    _call_with_dummies(fn)
                else:
                    runpy.run_path(str(root / entry["file"]), run_name="__main__")
            result["entry_ok"] = True
        except SystemExit as exc:
            result["entry_ok"] = exc.code in (0, None)
            if not result["entry_ok"]:
                result["entry_error"] = f"SystemExit({exc.code!r})"
        except BaseException as exc:  # noqa: BLE001 - report anything the target raises
            result["entry_error"] = "".join(traceback.format_exception_only(exc)).strip()[:500]

    if not _state.active:
        result["driver_init"] = bool(telltale.init())

    spans_file = Path(cfg["spans_path"])
    telltale.flush(5)
    seen = _seen_endpoints(spans_file)
    for probe in cfg.get("probes", []):
        if probe["endpoint_id"] in seen:
            result["probes"].append({**probe, "status": "covered by entry run"})
            continue
        try:
            with _deadline(float(cfg.get("probe_timeout_s", 10))):
                fn = _resolve(probe["file"], probe["qualname"])
                _call_with_dummies(fn)
            result["probes"].append({**probe, "status": "ok"})
        except BaseException as exc:  # noqa: BLE001
            msg = "".join(traceback.format_exception_only(exc)).strip()[:300]
            result["probes"].append({**probe, "status": "raised", "error": msg})

    telltale.flush(5)
    telltale.shutdown()
    Path(cfg["result_path"]).write_text(json.dumps(result, default=repr), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
