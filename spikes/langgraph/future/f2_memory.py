"""F2: campaign memory across windows via OUR store (Protocol; JSON-file impl, swappable for a DB).
Also checks LangGraph's own BaseStore (InMemoryStore) works cross-thread, to show the optional framework helper."""
import json, pathlib, tempfile
from typing import Protocol
from langchain_core.messages import HumanMessage
from common import ScriptChat, tool_loop

class CampaignStore(Protocol):
    def known(self) -> list[dict]: ...
    def add(self, c: dict) -> bool: ...          # False if already reported (dedup)

class JsonStore:
    def __init__(self, path): self.p = pathlib.Path(path)
    def known(self): return json.loads(self.p.read_text()) if self.p.exists() else []
    def add(self, c):
        k = self.known()
        if any(x["key"] == c["key"] for x in k): return False
        self.p.write_text(json.dumps(k + [c])); return True

def investigate(window: str, store: CampaignStore, campaigns_found: list[dict]):
    seen = {}
    def recall(_): return json.dumps(store.known())         # a tool/prompt injection of prior campaigns
    def report(args):
        new = [c for c in args["campaigns"] if store.add(c)]
        return json.dumps({"new": [c["key"] for c in new], "duplicates": [c["key"] for c in args["campaigns"] if c not in new]})
    llm = ScriptChat(script=[("recall_campaigns", {}), ("submit", {"campaigns": campaigns_found}), "done"])
    g = tool_loop(llm, {"recall_campaigns": recall, "submit": report})
    r = g.invoke({"messages": [HumanMessage(f"window {window}")]})
    return [m.content for m in r["messages"] if m.type == "tool"]

if __name__ == "__main__":
    st = JsonStore(pathlib.Path(tempfile.mkdtemp()) / "campaigns.json")
    sqli = {"key": "sqli:203.0.113.7", "ips": ["203.0.113.7"]}; scan = {"key": "scan:198.51.100.9", "ips": ["198.51.100.9"]}
    print("window 1:", investigate("w1", st, [sqli]))
    print("window 2:", investigate("w2", st, [sqli, scan]))   # w2 recalls sqli from w1; sqli reported as duplicate
    from langgraph.store.memory import InMemoryStore
    s = InMemoryStore(); s.put(("campaigns",), sqli["key"], sqli)
    print("langgraph BaseStore (optional) get:", s.get(("campaigns",), sqli["key"]).value, "| search:", [i.key for i in s.search(("campaigns",))])
