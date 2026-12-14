"""``make models`` / ``telltale demo models`` (M13-Q4): fetch the decision model files.

1. Third-party models from Hugging Face at pinned revisions, license-checked (M05's
   ``telltale_models.fetch``): the ModernBERT-base encoder and the interim injection classifier.
2. Telltale's trained model (ONNX + adapter + heads) from a GitHub release asset:
   ``demo.release.url`` (+ ``asset``, optional ``sha256``), unpacked into ``demo.release.dest``.
   ``<dest>/current`` is pointed at it only when ``current`` doesn't exist yet: an existing
   ``current`` (e.g. a model trained on this machine) is never changed.

Nothing here is fatal for the demo: with no release URL, a missing asset (404) or no network,
the server uses the rules plus the interim classifier (or rules only) and the demo still runs.
Exit code 1 only for a corrupt download (checksum mismatch, bad archive).
"""

from __future__ import annotations

import hashlib
import shutil
import tarfile
import tempfile
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from telltale_core.config import Settings
from telltale_core.retry import RetryPolicy, is_retryable_network, retry_call

BASE_MODELS = ("modernbert-base", "protectai-deberta-v3-injection-v2")
REQUIRED = ("meta.json", "model.onnx")
CHUNK = 1 << 20


@dataclass
class ModelsResult:
    lines: list[str] = field(default_factory=list)
    failed: bool = False
    installed: Path | None = None

    def say(self, text: str) -> None:
        self.lines.append(text)


def resolve_dest(settings: Settings, root: Path | None = None) -> Path:
    dest = Path(settings.demo.release.dest).expanduser()
    if not dest.is_absolute() and root is not None:
        dest = root / dest
    return dest


def fetch_base_models(dest: Path, out: ModelsResult) -> None:
    """Hugging Face models at pinned revisions (license-checked); failures are warnings."""
    try:
        from telltale_models.fetch import fetch
    except ImportError:
        out.say("base models: telltale-models not installed; skipped")
        return
    for name in BASE_MODELS:
        try:
            path = fetch(name, dest)
            out.say(f"base models: {name} → {path}")
        except Exception as exc:  # network, hub, license: the demo still runs
            out.say(f"base models: {name} not fetched ({str(exc)[:200]}); continuing")


def _download(
    url: str, to: Path, timeout_s: float = 60.0, retry: RetryPolicy | None = None
) -> None:
    """Download with retries (H03-T02): timeouts, connection errors and 429/5xx are retried
    with backoff (``harness.retry_*``); a 404 or other 4xx fails at once."""

    def once() -> None:
        req = urllib.request.Request(url, headers={"User-Agent": "telltale-models-fetch"})  # noqa: S310
        with urllib.request.urlopen(req, timeout=timeout_s) as resp, to.open("wb") as fh:  # noqa: S310
            shutil.copyfileobj(resp, fh, CHUNK)

    retry_call(once, retry or RetryPolicy(), is_retryable_network, what=f"download {url}")


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(CHUNK), b""):
            h.update(chunk)
    return h.hexdigest()


def _safe_extract(archive: Path, into: Path) -> Path:
    """Unpack a tar.gz into ``into``; refuses links and paths outside it. Returns the model
    dir (the single top-level folder, or ``into`` when files are at the top)."""
    with tarfile.open(archive, "r:*") as tar:
        tar.extractall(into, filter="data")
    entries = [p for p in into.iterdir() if not p.name.startswith(".")]
    if len(entries) == 1 and entries[0].is_dir():
        return entries[0]
    return into


def install_release(settings: Settings, dest: Path, out: ModelsResult) -> None:
    rel = settings.demo.release
    if not rel.url:
        out.say(
            "trained model: not published yet (demo.release.url is empty); the server will use "
            "the rules plus the interim classifier"
        )
        return
    downloads = dest / "downloads"
    downloads.mkdir(parents=True, exist_ok=True)
    asset = downloads / rel.asset
    if asset.is_file() and rel.sha256 and _sha256(asset) == rel.sha256:
        out.say(f"trained model: {rel.asset} already downloaded")
    else:
        part = asset.with_suffix(asset.suffix + ".part")
        try:
            _download(rel.url, part, retry=RetryPolicy.from_settings(settings))
        except urllib.error.HTTPError as exc:
            part.unlink(missing_ok=True)
            reason = "asset not found" if exc.code == 404 else f"HTTP {exc.code}"
            out.say(
                f"trained model: {reason} at {rel.url}; skipped. The server will use the rules "
                "plus the interim classifier (set demo.release.url once the release is published)"
            )
            return
        except (urllib.error.URLError, OSError, TimeoutError) as exc:
            part.unlink(missing_ok=True)
            out.say(f"trained model: download failed ({str(exc)[:200]}); skipped")
            return
        if rel.sha256 and _sha256(part) != rel.sha256:
            part.unlink(missing_ok=True)
            out.say(f"trained model: checksum mismatch for {rel.asset} (expected {rel.sha256})")
            out.failed = True
            return
        part.replace(asset)
        out.say(f"trained model: downloaded {rel.asset}")
    with tempfile.TemporaryDirectory(dir=dest) as tmp:
        try:
            model_dir = _safe_extract(asset, Path(tmp))
        except (tarfile.TarError, OSError) as exc:
            out.say(f"trained model: {rel.asset} is not a valid archive ({str(exc)[:200]})")
            out.failed = True
            return
        missing = [f for f in REQUIRED if not (model_dir / f).is_file()]
        if missing:
            out.say(f"trained model: {rel.asset} lacks {', '.join(missing)}; not installed")
            out.failed = True
            return
        name = model_dir.name if model_dir != Path(tmp) else _stem(rel.asset)
        target = dest / name
        if target.exists():
            shutil.rmtree(target)
        shutil.move(str(model_dir), target)
    out.installed = target
    out.say(f"trained model: installed → {target}")
    current = dest / "current"
    if current.exists() or current.is_symlink():
        out.say(f"trained model: {current} kept (→ {current.resolve().name}); not changed")
    else:
        current.symlink_to(name)
        out.say(f"trained model: {current} → {name}")


def _stem(asset: str) -> str:
    for suffix in (".tar.gz", ".tgz", ".tar"):
        if asset.endswith(suffix):
            return asset[: -len(suffix)]
    return asset


def fetch_models(
    settings: Settings,
    *,
    root: Path | None = None,
    base: bool = True,
    base_fetcher: Callable[[Path, ModelsResult], None] = fetch_base_models,
) -> ModelsResult:
    out = ModelsResult()
    dest = resolve_dest(settings, root)
    dest.mkdir(parents=True, exist_ok=True)
    if base:
        base_fetcher(dest, out)
    install_release(settings, dest, out)
    return out


__all__ = ["BASE_MODELS", "ModelsResult", "fetch_models", "install_release", "resolve_dest"]
