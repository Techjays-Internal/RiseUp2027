"""F2 (+ dedup half of F3): campaign memory behind OUR interface; framework only supplies deps injection.
Window 1 finds campaign A; window 2 sees A via a recall tool (from the store) and the harness dedups notifications."""
import json, sqlite3, hashlib
from dataclasses import dataclass
from typing import Protocol
from common import *
from pydantic import BaseModel
from pydantic_ai import Agent, RunContext
from pydantic_ai.models.function import FunctionModel

class CampaignStore(Protocol):            # OUR interface: swap SQLite for Postgres/JSON file freely
    def known(self) -> list[dict]: ...
    def upsert(self, fp: str, c: dict, window: str) -> bool: ...   # True if new

class SqliteStore:
    def __init__(self, path):
        self.db = sqlite3.connect(path, check_same_thread=False); self.db.execute("create table if not exists c(fp text primary key, body text, first_window text)")
    def known(self): return [json.loads(b) | {"fp": f} for f, b, _ in self.db.execute("select * from c")]
    def upsert(self, fp, c, window):
        new = self.db.execute("select 1 from c where fp=?", (fp,)).fetchone() is None
        if new: self.db.execute("insert into c values(?,?,?)", (fp, json.dumps(c), window)); self.db.commit()
        return new

class Camp(BaseModel):
    ip: str; technique: str
class Report(BaseModel):
    campaigns: list[Camp]
    continuing: list[str] = []

@dataclass
class Deps:
    store: CampaignStore

def fingerprint(c: Camp) -> str: return hashlib.sha1(f"{c.ip}|{c.technique}".encode()).hexdigest()[:10]

def make_policy(found: list[dict]):
    def policy(messages, info):
        rets = returned(messages)
        if not rets: return call("recall_campaigns", {}, 1)
        prior = rets[0].content
        return call(info.output_tools[0].name, {"campaigns": found, "continuing": [p["ip"] for p in prior if any(p["ip"] == f["ip"] for f in found)]}, 2)
    return policy

def investigate(window: str, found: list[dict], store: CampaignStore, notified: list):
    agent = Agent(FunctionModel(make_policy(found)), deps_type=Deps, output_type=Report)
    @agent.tool
    def recall_campaigns(ctx: RunContext[Deps]) -> list[dict]:
        return ctx.deps.store.known()
    out = agent.run_sync(f"window {window}", deps=Deps(store)).output
    for c in out.campaigns:                      # harness (not prompt) does dedup + notify
        if store.upsert(fingerprint(c), c.model_dump(), window): notified.append((window, c.ip))
    return out

if __name__ == "__main__":
    import tempfile, os
    path = os.path.join(tempfile.mkdtemp(), "mem.sqlite"); notified = []
    A = {"ip": "1.2.3.4", "technique": "SQLi"}; B = {"ip": "5.6.7.8", "technique": "XSS"}
    r1 = investigate("W1", [A], SqliteStore(path), notified)
    r2 = investigate("W2", [A, B], SqliteStore(path), notified)   # NEW store object == new process equivalent
    print("W1 continuing:", r1.continuing, "| W2 continuing (saw W1's campaign):", r2.continuing)
    print("notifications (dedup: A only once):", notified)
