"""'Models' for the hand-written raw loop. Each policy takes the conversation and returns the next
assistant turn (OpenAI chat format) with zero or more tool calls.

  OpenAIToolPolicy - a real LLM through any OpenAI-compatible endpoint (Gemini, OpenAI, SubAPI)
  RulePolicy       - deterministic stand-in used with --no-llm: same tools, same loop, no API key needed
"""

import json
import re
import time
from dataclasses import dataclass, field

from .inventory import parse_request_rules
from .tools import norm_size


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: str  # JSON text, exactly as a model would send it


@dataclass
class PolicyStep:
    assistant: dict
    calls: list[ToolCall] = field(default_factory=list)
    input_tokens: int = 0
    output_tokens: int = 0
    latency_ms: float = 0.0
    text: str | None = None


class OpenAIToolPolicy:
    def __init__(self, client, model: str) -> None:
        self.client, self.model = client, model
        self.name = model

    async def step(self, messages: list[dict], tools: list[dict]) -> PolicyStep:
        t = time.perf_counter()
        resp = await self.client.chat.completions.create(model=self.model, messages=messages, tools=tools, tool_choice="auto")
        latency = (time.perf_counter() - t) * 1000
        msg = resp.choices[0].message
        # Keep every field the provider sent back (Gemini needs its thought signatures echoed on the next turn).
        assistant = msg.model_dump(exclude_none=True)
        assistant["role"] = "assistant"
        assistant.setdefault("content", "")
        calls = [ToolCall(tc.id, tc.function.name, tc.function.arguments or "{}") for tc in (msg.tool_calls or [])]
        usage = resp.usage
        return PolicyStep(assistant, calls, getattr(usage, "prompt_tokens", 0) or 0,
                          getattr(usage, "completion_tokens", 0) or 0, latency, msg.content)


def _units_from_size(size: str) -> int | None:
    s = (size or "").lower()
    if "dozen" in s:
        return 12
    m = re.search(r"(\d+)\s*(pieces|piece|pcs|pc|eggs|units|nos)\b", s)
    return int(m.group(1)) if m else None


class RulePolicy:
    """Deterministic policy: check inventory, register parsed requests, then for each item search and take the
    first in-stock candidate whose name matches (preferred words or the item name), avoids excluded words and
    has the required size. This is the pre-LLM baseline; the golden set shows where it fails."""

    name = "rules (no LLM)"

    def __init__(self, message: str, watchlist: list[dict]) -> None:
        self.requests = parse_request_rules(message, watchlist)
        self.started = False
        self.items: dict[str, dict] = {}   # item_id -> latest view
        self.queue: list[str] = []
        self.current: str | None = None
        self.unavailable: list[str] = []
        self.added: list[str] = []
        self.rescan: list[str] = []
        self.n = 0

    def _call(self, name: str, args: dict) -> ToolCall:
        self.n += 1
        return ToolCall(f"rule_{self.n}", name, json.dumps(args))

    @staticmethod
    def _results(messages: list[dict]) -> list[tuple[str, dict]]:
        tail = []
        for m in reversed(messages):
            if m["role"] != "tool":
                names = {tc["id"]: tc["function"]["name"] for tc in m.get("tool_calls") or []}
                break
            tail.append(m)
        else:
            names = {}
        return [(names.get(m["tool_call_id"], ""), json.loads(m["content"])) for m in reversed(tail)]

    def _pick(self, item: dict, candidates: list[dict]) -> dict | None:
        prefer = item.get("preferred_words") or [w[:-1] if w.endswith("s") else w
                                                 for w in re.split(r"[^a-z0-9]+", item["name"].lower()) if len(w) > 2]
        exclude = item.get("excluded_words") or []
        size = item.get("required_size")
        for c in candidates:
            n = (c["name"] or "").lower()
            if not c["in_stock"] or not any(p in n for p in prefer) or any(e in n for e in exclude):
                continue
            if size and norm_size(c["size"] or "") != norm_size(size):
                continue
            return c
        return None

    async def step(self, messages: list[dict], tools: list[dict]) -> PolicyStep:
        calls: list[ToolCall] = []
        if not self.started:
            self.started = True
            calls = [self._call("check_inventory", {})] + [self._call("add_request", r) for r in self.requests]
        else:
            for name, res in self._results(messages):
                for view in res.get("to_buy", []) + ([res] if name == "add_request" and res.get("ok") else []):
                    if view["item_id"] not in self.items:
                        self.queue.append(view["item_id"])
                    self.items[view["item_id"]] = view
                if name == "check_inventory":
                    self.rescan = res.get("rescan", [])
                if name == "search_products" and self.current:
                    item = self.items[self.current]
                    cands = res.get("candidates", [])
                    # Code ranked the candidates for this item (fits / best); otherwise fall back to the old rule.
                    c = next((x for x in cands if x.get("best")), None) if any("fits" in x for x in cands) \
                        else self._pick(item, cands)
                    if c:
                        units = c.get("units") or _units_from_size(c["size"]) or item.get("usual_units_per_pack", 1)
                        calls.append(self._call("add_to_cart", {
                            "item_id": self.current, "spin_id": c["spin_id"], "units_in_pack": units,
                            "reason": "rule: the top-ranked product that fits the item (exact product, size, rating, cost for the need)"}))
                    else:
                        reason = (res["error"][:160] if res.get("error")
                                  else "no in-stock result matched the name, size and excluded words")
                        calls.append(self._call("mark_unavailable", {"item_id": self.current, "reason": reason}))
                if name == "add_to_cart":
                    if res.get("ok"):
                        self.added.append(self.current)
                    else:
                        calls.append(self._call("mark_unavailable", {"item_id": self.current, "reason": res["error"]}))
                if name == "mark_unavailable" and res.get("ok"):
                    self.unavailable.append(self.current)
            if not calls:
                if self.queue:
                    self.current = self.queue.pop(0)
                    calls = [self._call("search_products", {"query": self.items[self.current]["search_query"],
                                                            "item_id": self.current})]
                else:
                    parts = []
                    if self.added:
                        parts.append(f"Cart has {len(self.added)} item(s): {', '.join(self.items[i]['name'] for i in self.added)}.")
                    if self.unavailable:
                        parts.append(f"Unavailable: {', '.join(self.items[i]['name'] for i in self.unavailable)}.")
                    if self.rescan:
                        parts.append(f"Please rescan: {', '.join(self.rescan)}.")
                    calls = [self._call("finish", {"summary": " ".join(parts) or "Everything is stocked - nothing to order."})]
        assistant = {"role": "assistant", "content": "", "tool_calls": [
            {"id": c.id, "type": "function", "function": {"name": c.name, "arguments": c.arguments}} for c in calls]}
        return PolicyStep(assistant, calls)
