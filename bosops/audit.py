"""Append-only, hash-chained audit log (JSON lines).

Every proposal, approval, denial, dry run, execution and rollback is one entry.
Each entry carries the hash of the previous one, so editing or deleting an
entry in the middle is detectable by verify(). (Tamper-EVIDENT, not tamper-proof:
a real deployment would ship entries to an append-only store.)
"""
import hashlib
import json
from pathlib import Path


def _h(prev, body):
    return hashlib.sha256((prev + json.dumps(body, sort_keys=True)).encode()).hexdigest()


class AuditLog:
    def __init__(self, path, clock):
        self.path = Path(path)
        self.clock = clock
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.touch(exist_ok=True)

    def entries(self):
        return [json.loads(l) for l in self.path.read_text().splitlines() if l.strip()]

    def append(self, actor, event, incident, proposal=None, **data):
        prev = "0" * 64
        seq = 0
        rows = self.entries()
        if rows:
            prev, seq = rows[-1]["hash"], rows[-1]["seq"] + 1
        body = {"seq": seq, "ts": self.clock().strftime("%Y-%m-%dT%H:%M:%SZ"), "actor": actor,
                "event": event, "incident": incident, "proposal": proposal, "data": data}
        body["prev"] = prev
        body["hash"] = _h(prev, {k: v for k, v in body.items() if k not in ("hash",)})
        with self.path.open("a") as f:
            f.write(json.dumps(body, sort_keys=True) + "\n")
        return body

    def verify(self):
        prev = "0" * 64
        for i, e in enumerate(self.entries()):
            body = {k: v for k, v in e.items() if k != "hash"}
            if e["seq"] != i or e["prev"] != prev or _h(prev, body) != e["hash"]:
                return False, f"chain broken at seq {i}"
            prev = e["hash"]
        return True, "ok"
