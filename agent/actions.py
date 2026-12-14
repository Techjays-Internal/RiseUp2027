"""Pending actions: Sherlog proposes, a human decides. Nothing here changes any firewall.

`propose` files a record in state/pending_actions.json. `approve` and `deny` record a human decision. "Approved"
means a person said yes; this file is what an applier would read, and Sherlog has no applier.
Eval runs use mode="auto_deny": records are kept in memory with status auto_denied and no file is touched.
"""
from __future__ import annotations

import hashlib
import json
import os
import pathlib
import tempfile
import threading
import time
from datetime import datetime, timezone
from typing import Callable

from agent.policy import Policy
from agent.schemas import Period, RecommendedAction

ROOT = pathlib.Path(__file__).resolve().parents[1]
DEFAULT_PATH = ROOT / "state" / "pending_actions.json"


class ActionError(Exception):
    pass


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def action_id(a: RecommendedAction, period: Period) -> str:
    key = f"{a.type.value}|{a.target}|{period.start.isoformat()}|{period.end.isoformat()}"
    return "act-" + hashlib.sha1(key.encode()).hexdigest()[:8]


class PendingActions:
    def __init__(self, path: pathlib.Path | str | None = DEFAULT_PATH, mode: str = "file"):
        self.path = pathlib.Path(path) if path else None
        self.auto_deny = mode == "auto_deny"
        self._lock = threading.RLock()
        self._mem: list[dict] = []

    # -- storage -------------------------------------------------------------------------------------
    def _load(self) -> list[dict]:
        if self.auto_deny or self.path is None:
            return self._mem
        if not self.path.exists():
            return []
        try:
            data = json.loads(self.path.read_text())
            if not isinstance(data, list):
                raise ValueError("not a list")
            return data
        except (OSError, ValueError):
            self.path.rename(self.path.with_name(f"{self.path.name}.corrupt-{int(time.time())}"))   # keep it, start clean
            return []

    def _save(self, records: list[dict]) -> None:
        if self.auto_deny or self.path is None:
            self._mem = records
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=self.path.parent, prefix=self.path.name + ".")
        try:
            with os.fdopen(fd, "w") as f:
                json.dump(records, f, indent=2)
            os.replace(tmp, self.path)
        finally:
            if os.path.exists(tmp):
                os.unlink(tmp)

    # -- API -----------------------------------------------------------------------------------------
    def list(self, status: str | None = None) -> list[dict]:
        with self._lock:
            return [r for r in self._load() if status is None or r["status"] == status]

    def propose(self, a: RecommendedAction, period: Period) -> dict:
        """File a proposal (the policy has already passed). The same action for the same window is filed once."""
        with self._lock:
            recs, aid = self._load(), action_id(a, period)
            for r in recs:
                if r["id"] == aid:
                    return r
            rec = {"id": aid, "status": "auto_denied" if self.auto_deny else "pending", "type": a.type.value,
                   "target": a.target, "ttl_hours": a.ttl_hours, "confidence": a.confidence, "rationale": a.rationale,
                   "period": {"start": period.start.isoformat(), "end": period.end.isoformat()},
                   "created_at": _now(), "decided_at": _now() if self.auto_deny else None,
                   "decided_by": "auto_deny" if self.auto_deny else None}
            self._save(recs + [rec])
            return rec

    def _decide(self, aid: str, status: str, by: str, policy: Policy | None) -> dict:
        with self._lock:
            recs = self._load()
            rec = next((r for r in recs if r["id"] == aid), None)
            if rec is None:
                raise ActionError(f"no such action: {aid}")
            if rec["status"] != "pending":
                raise ActionError(f"{aid} is already {rec['status']}")
            if status == "approved" and policy is not None:
                why = policy.check(RecommendedAction(type=rec["type"], target=rec["target"], ttl_hours=rec["ttl_hours"],
                                                     confidence=rec["confidence"], rationale=rec["rationale"]))
                if why:
                    raise ActionError(f"cannot approve {aid}: {why}")
            rec.update(status=status, decided_at=_now(), decided_by=by)
            self._save(recs)
            return rec

    def approve(self, aid: str, *, by: str, policy: Policy) -> dict:
        if self.auto_deny:
            raise ActionError("eval runs cannot approve actions")
        return self._decide(aid, "approved", by, policy)

    def deny(self, aid: str, *, by: str) -> dict:
        if self.auto_deny:
            raise ActionError("eval runs cannot approve actions")
        return self._decide(aid, "denied", by, None)


def review(pa: PendingActions, ids: list[str], policy: Policy, *, ask: Callable[[dict], bool] | None, by: str) -> None:
    """Ask a human about each pending action. With no way to ask (no terminal), leave everything pending."""
    if ask is None:
        return
    for rec in [r for r in pa.list("pending") if r["id"] in ids]:
        try:
            (pa.approve(rec["id"], by=by, policy=policy) if ask(rec) else pa.deny(rec["id"], by=by))
        except ActionError as e:
            print(f"  {e}")
