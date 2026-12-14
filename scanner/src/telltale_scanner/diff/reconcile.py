"""Reconcile a diff scan's endpoints with the manifest (M08-T05).

For the rescanned files:

- same ID, same code hash → unchanged; same ID, new code hash → ``code_changed`` (the namer
  already renamed it unless the name is locked);
- new ID whose function carries ``@telltale.capture(endpoint="ep_old")`` → keeps ``ep_old``;
- new ID that matches a vanished manifest endpoint by code similarity (or the same symbol in
  a renamed file) → keeps the old ID (``renamed`` / ``moved``), with a history row;
- other new IDs → ``added``;
- manifest endpoints in rescanned or deleted files that are gone → ``removed``;
- a function that had ``@telltale.capture`` at the base commit and lost it, or an entry file
  that lost ``telltale.init()`` → regression alert (the scanner does not silently re-add it).
"""

from __future__ import annotations

import ast
import difflib
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from telltale_core.manifest import Manifest, ManifestEndpoint, SessionConfig, merge_names
from telltale_core.schema import EndpointStatus
from telltale_scanner.patch import git_ops, locate
from telltale_scanner.writer import build_manifest

SIMILARITY = 0.75


@dataclass
class DiffContext:
    """What changed between the base commit and HEAD (JSON-able for the graph state)."""

    base_sha: str
    head_sha: str
    changed: list[str]  # .py files added/modified/renamed (new paths)
    importers: list[str]  # .py files rescanned because they import a changed module
    deleted: list[str]  # .py files deleted
    renamed: dict[str, str] = field(default_factory=dict)  # old path → new path
    # unchanged files with a known model/tool endpoint, scanned so discovery knows the repo
    # is an agent (sinks only become endpoints in agent repos); not reported as changed
    anchors: list[str] = field(default_factory=list)

    @property
    def scope(self) -> list[str]:
        return sorted(set(self.changed) | set(self.importers))

    @property
    def scan_files(self) -> list[str]:
        return sorted(set(self.scope) | set(self.anchors))

    def to_dict(self) -> dict[str, Any]:
        return {
            "base_sha": self.base_sha,
            "head_sha": self.head_sha,
            "changed": self.changed,
            "importers": self.importers,
            "deleted": self.deleted,
            "renamed": self.renamed,
            "anchors": self.anchors,
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> DiffContext:
        return cls(**d)


@dataclass
class Reconciled:
    endpoints: list[dict[str, Any]]  # rescanned endpoints, carried IDs applied
    manifest: Manifest
    changes: list[dict[str, Any]]  # history rows / CLI lines
    regressions: list[str]
    regression_ids: set[str]
    regression_init_files: set[str]


def _function_node(source: str | None, qualname: str) -> ast.AST | None:
    if not source:
        return None
    tree = locate.parse(source)
    if tree is None:
        return None

    def visit(body: list[ast.stmt], prefix: str) -> ast.AST | None:
        for node in body:
            if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
                q = f"{prefix}{node.name}"
                if q == qualname:
                    return node
                found = visit(node.body, f"{q}.")
                if found:
                    return found
            elif isinstance(node, ast.ClassDef):
                found = visit(node.body, f"{prefix}{node.name}.")
                if found:
                    return found
        return None

    return visit(tree.body, "")


def _body_text(source: str | None, qualname: str) -> str:
    """The function's body (no decorators, no ``def`` line) for similarity."""
    node = _function_node(source, qualname)
    if node is None or not getattr(node, "body", None):
        return ""
    return "\n".join(ast.unparse(s) for s in node.body)  # type: ignore[attr-defined]


def _capture_endpoint(source: str | None, qualname: str) -> str | None:
    node = _function_node(source, qualname)
    for d in getattr(node, "decorator_list", []) or []:
        if locate.is_telltale_capture(d) and isinstance(d, ast.Call):
            for kw in d.keywords:
                if kw.arg == "endpoint" and isinstance(kw.value, ast.Constant):
                    return str(kw.value.value)
    return None


def _has_capture(source: str | None, qualname: str) -> bool:
    node = _function_node(source, qualname)
    return any(locate.is_telltale_capture(d) for d in getattr(node, "decorator_list", []) or [])


def _has_init(source: str | None) -> bool:
    tree = locate.parse(source or "")
    return bool(tree and locate.has_init(tree))


def reconcile(
    *,
    repo: Path,
    tree: Path,
    ctx: DiffContext,
    named: list[dict[str, Any]],
    existing: Manifest | None,
    repo_id: str,
    scan_id: str,
) -> Reconciled:
    now = datetime.now(UTC).isoformat()
    scope = set(ctx.scan_files)
    gone_files = set(ctx.deleted) | set(ctx.renamed)
    old_eps = {e.id: e for e in existing.endpoints} if existing else {}
    in_scope_old = {
        i: e
        for i, e in old_eps.items()
        if e.location is not None
        and e.status != EndpointStatus.REMOVED
        and (e.location.file in scope or e.location.file in gone_files)
    }
    base_cache: dict[str, str | None] = {}

    def base_src(path: str) -> str | None:
        if path not in base_cache:
            base_cache[path] = git_ops.show_file(repo, ctx.base_sha, path)
        return base_cache[path]

    def head_src(path: str) -> str | None:
        p = tree / path
        return p.read_text(encoding="utf-8", errors="replace") if p.is_file() else None

    changes: list[dict[str, Any]] = []
    out: list[dict[str, Any]] = []
    claimed: set[str] = set()
    new_ids = {ep["id"] for ep in named}

    def row(change: str, ep_id: str, name: str | None, **kw: Any) -> None:
        changes.append(
            {"scan_id": scan_id, "at": now, "change": change, "endpoint_id": ep_id, "name": name}
            | kw
        )

    vanished = {i: e for i, e in in_scope_old.items() if i not in new_ids}
    for ep in named:
        ep = dict(ep)
        old = old_eps.get(ep["id"])
        loc = {"file": ep["file"], "symbol": ep["symbol"]}
        if old is not None:
            claimed.add(ep["id"])
            if old.code_hash and old.code_hash != ep.get("code_hash"):
                row(
                    "code_changed",
                    ep["id"],
                    ep.get("name"),
                    old_hash=old.code_hash,
                    new_hash=ep.get("code_hash"),
                    renamed=not old.name_locked,
                    old_name=old.name,
                    location=loc,
                )
            out.append(ep)
            continue
        carried: str | None = None
        how = ""
        dec = _capture_endpoint(head_src(ep["file"]), ep["symbol"])
        if dec and dec in vanished and dec not in claimed:
            carried, how = dec, "decorator"
        if carried is None:
            best, best_ratio = None, 0.0
            new_body = _body_text(head_src(ep["file"]), ep["symbol"])
            for i, o in vanished.items():
                if i in claimed or o.kind != ep["kind"] or o.location is None:
                    continue
                old_file, old_sym = o.location.file, o.location.symbol
                if ctx.renamed.get(old_file) == ep["file"] and old_sym == ep["symbol"]:
                    best, best_ratio = i, 1.0
                    break
                old_body = _body_text(base_src(old_file), old_sym)
                if not old_body or not new_body:
                    continue
                r = difflib.SequenceMatcher(a=old_body, b=new_body, autojunk=False).ratio()
                if r > best_ratio:
                    best, best_ratio = i, r
            if best is not None and best_ratio >= SIMILARITY:
                carried, how = best, f"code similarity {best_ratio:.2f}"
        if carried is not None:
            o = vanished[carried]
            claimed.add(carried)
            assert o.location is not None
            change = "moved" if o.location.file != ep["file"] else "renamed"
            row(
                change,
                carried,
                ep.get("name"),
                old_location={"file": o.location.file, "symbol": o.location.symbol},
                location=loc,
                new_id_would_be=ep["id"],
                matched_by=how,
                old_name=o.name,
            )
            ep["carried_from"] = ep["id"]
            ep["id"] = carried
            ep["status"] = "changed"
            out.append(ep)
            continue
        row("added", ep["id"], ep.get("name"), location=loc)
        out.append(ep)

    removed = [i for i in in_scope_old if i not in claimed and i not in {e["id"] for e in out}]
    for i in removed:
        o = in_scope_old[i]
        row(
            "removed",
            i,
            o.name,
            location={"file": o.location.file, "symbol": o.location.symbol} if o.location else None,
        )

    # regressions: Telltale code that was there at the base commit and is gone now
    regressions: list[str] = []
    reg_ids: set[str] = set()
    for ep in out:
        if (ep.get("layer") or "L3") != "L3":
            continue
        head = head_src(ep["file"])
        if _has_capture(head, ep["symbol"]):
            continue
        old = old_eps.get(ep["id"])
        old_file = old.location.file if old and old.location else ep["file"]
        old_sym = old.location.symbol if old and old.location else ep["symbol"]
        if _has_capture(base_src(old_file), old_sym):
            msg = (
                f"@telltale.capture removed from {ep['file']}:{ep['symbol']} ({ep['id']}); "
                "its calls are no longer captured"
            )
            regressions.append(msg)
            reg_ids.add(ep["id"])
            row("regression", ep["id"], ep.get("name"), detail=msg)
    reg_init: set[str] = set()
    for f in ctx.changed:
        if _has_init(base_src(f)) and not _has_init(head_src(f)):
            msg = f"telltale.init() removed from {f}; auto-instrumentation no longer starts"
            regressions.append(msg)
            reg_init.add(f)
            row("regression", "-", None, detail=msg, file=f)

    manifest = merge_manifest(existing, out, removed, scope | gone_files, repo_id)
    return Reconciled(
        endpoints=out,
        manifest=manifest,
        changes=changes,
        regressions=regressions,
        regression_ids=reg_ids,
        regression_init_files=reg_init,
    )


def merge_manifest(
    existing: Manifest | None,
    rescanned: list[dict[str, Any]],
    removed: list[str],
    scope: set[str],
    repo_id: str,
) -> Manifest:
    """Rescanned endpoints replace their entries; out-of-scope entries stay as they were;
    removed ones get ``status: removed``."""
    session = existing.session.source if existing and existing.session else "generated"
    fresh = build_manifest(repo_id, session, rescanned, None)
    if existing is None:
        return fresh
    by_id: dict[str, ManifestEndpoint] = {e.id: e for e in fresh.endpoints}
    merged: list[ManifestEndpoint] = []
    for old in existing.endpoints:
        if old.id in by_id:
            merged.append(by_id.pop(old.id))
        elif old.id in removed:
            merged.append(old.model_copy(update={"status": EndpointStatus.REMOVED}))
        else:
            merged.append(old)  # out of scope (or already removed): unchanged
    merged.extend(by_id.values())
    result = existing.model_copy(
        update={
            "endpoints": merged,
            "session": existing.session or SessionConfig(source=session),
        }
    )
    result._raw = existing._raw  # noqa: SLF001 - keep comments on save
    return merge_names(existing, result)
