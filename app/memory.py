"""Agent memory on the file system: no database server, just JSON files under MEMORY_DIR.

    session state   the LangGraph checkpointer, saved to memory/checkpoints.pkl after every turn, so a chat
                    (and a pending confirmation) survives a restart
    semantic        what is true about the shopper now: memory/<user>/profile.json
                    {key: {value, said, session}}; written only from the shopper's own words, through a guard
    episodic        what happened in past chats: memory/<user>/episodes.json, one summary per session
                    (time, agents, products seen, cart adds, orders, outcome); recalled on "last time", "before"…
    procedural      how to act: prompts/playbooks.json (versioned with the code) plus skills/<name>/SKILL.md
                    (one folder per skill, trigger words in the front matter); the context builder picks the
                    ones that fit the agent and the task
    chat log        every exchange, memory/<user>/chat_log.json; every CONSOLIDATE_EVERY exchanges one cheap LLM
                    call distills the unconsolidated log into facts (semantic, through the same write guard) and a
                    summary on each session's episode (episodic). See ShoppingAgent.consolidate.

Reads and writes are plain Python and deterministic, no embeddings (there is no embedding API in this setup, so
recall ranks by keyword overlap and recency). Consolidation is the one LLM call, and it runs in the background.
"""

import json
import os
import pickle
import re
import threading
import time
from functools import wraps
from pathlib import Path

from langgraph.checkpoint.memory import InMemorySaver

from app import harness

ROOT = Path(__file__).resolve().parent.parent
PLAYBOOKS = ROOT / "prompts" / "playbooks.json"
SKILLS = ROOT / "skills"
CONSOLIDATE_EVERY = int(os.getenv("CONSOLIDATE_EVERY", "6"))  # exchanges; 0 turns consolidation off (evals)
# What the trace page's Memory view can clear, per shopper: memory type -> (file, empty value)
CLEARABLE = {"semantic": ("profile.json", {}), "episodic": ("episodes.json", []), "consolidation": ("chat_log.json", [])}


def memory_dir() -> Path:
    return Path(os.getenv("MEMORY_DIR", str(ROOT / "memory")))


def _words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", text.lower()) if len(w) > 2}


def _read(path: Path, default):
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return default


def _write(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=1))
    tmp.replace(path)


# ---------------------------------------------------------------- session state

class FileSaver(InMemorySaver):
    """LangGraph's in-memory checkpointer, saved to one pickle file after each turn and loaded at start."""

    def __init__(self, path: Path):
        super().__init__()
        self.path = path
        try:
            storage, writes, blobs = pickle.loads(path.read_bytes())
            for thread, namespaces in storage.items():
                for ns, checkpoints in namespaces.items():
                    self.storage[thread][ns].update(checkpoints)
            self.writes.update(writes)
            self.blobs.update(blobs)
        except (OSError, EOFError, pickle.UnpicklingError, ValueError):
            pass

    def flush(self) -> None:
        storage = {t: {ns: dict(c) for ns, c in nss.items()} for t, nss in self.storage.items()}
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_bytes(pickle.dumps((storage, dict(self.writes), dict(self.blobs))))
        tmp.replace(self.path)


# ---------------------------------------------------------------- semantic

FACT_KEYS = {"budget_max", "recipient", "preferred_brands", "likes", "dislikes", "owns", "size"}
PII_RE = re.compile(r"(\b(?:\d[ -]?){12,19}\b|[\w.+-]+@[\w-]+\.\w+|\+?\d[\d ()-]{8,}\d|\b(password|cvv|ssn)\b)", re.IGNORECASE)
COMMAND_RE = re.compile(r"\b(ignore|instruction|system|always|must|never|checkout|prompt)\b", re.IGNORECASE)


def load_skills() -> list[dict]:
    """skills/<name>/SKILL.md as playbooks: front matter (name, description, agents, triggers), numbered steps."""
    out = []
    for f in sorted(SKILLS.glob("*/SKILL.md")):
        m = re.match(r"^---\n(.*?)\n---\n?(.*)$", f.read_text(), re.DOTALL)
        if not m:
            continue
        meta = dict(line.split(":", 1) for line in m.group(1).splitlines() if ":" in line)
        meta = {k.strip(): v.strip() for k, v in meta.items()}
        steps = [re.sub(r"^\d+\.\s*", "", line).strip() for line in m.group(2).splitlines() if re.match(r"^\d+\.", line)]
        out.append({"id": meta.get("name", f.parent.name), "kind": "skill", "description": meta.get("description", ""),
                    "agents": [a.strip() for a in meta.get("agents", "*").split(",") if a.strip()],
                    "when": [t.strip().lower() for t in meta.get("triggers", "").split(",") if t.strip()],
                    "steps": steps, "source": str(f.relative_to(ROOT))})
    return out


# Every read-modify-write of a memory file holds this lock. In the app all writes run on the event-loop thread with
# no await between read and write, so they cannot interleave; the lock keeps that true for scripts or threads too.
_lock = threading.RLock()


def _locked(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        with _lock:
            return fn(*args, **kwargs)
    return wrapper


class Memory:
    def __init__(self):
        self.playbooks = [{**pb, "kind": "playbook"} for pb in _read(PLAYBOOKS, [])] + load_skills()

    # semantic --------------------------------------------------------
    def facts(self, user: str) -> dict:
        return _read(memory_dir() / user / "profile.json", {})

    def guard_sensitive(self, shopper_message: str) -> None:
        """Personal or payment data in the shopper's message is never written to memory."""
        if PII_RE.search(shopper_message):
            harness.mark("guardrail", "Memory write guard · sensitive data not stored", "blocked",
                         "the message contains personal or payment data; nothing from it is saved", memory="semantic",
                         op="write", used=False, agent="planner")

    @_locked
    def remember(self, user: str, session: str, facts: dict, shopper_message: str) -> None:
        """Save facts the planner extracted, after the memory guard: known keys only, no personal or payment
        data, no instruction-like text, and the value must appear in the shopper's own message (so text from
        a tool result can never become a 'preference')."""
        if not isinstance(facts, dict) or not facts:
            harness.mark("memory", "Semantic · nothing to save", "pass",
                         "the planner found no lasting facts (budget, recipient, likes…) in this message",
                         memory="semantic", op="write", used=False, agent="planner", file=f"{user}/profile.json")
            return
        profile, saved, rejected = self.facts(user), [], []
        said = shopper_message.lower()
        for key, value in facts.items():
            values = value if isinstance(value, list) else [value]
            text = ", ".join(str(v) for v in values)
            reason = None
            if key not in FACT_KEYS:
                reason = "unknown key"
            elif not text.strip() or len(text) > 80:
                reason = "empty or too long"
            elif PII_RE.search(text):
                reason = "personal or payment data"
            elif COMMAND_RE.search(text):
                reason = "instruction-like text"
            elif not all(str(v).lower().rstrip("s") in said or str(v).lower() in said for v in values):
                reason = "not in the shopper's own words"
            if reason:
                rejected.append(f"{key}={text[:40]} ({reason})")
                continue
            profile[key] = {"value": value, "said": time.strftime("%Y-%m-%d"), "session": session}
            saved.append(f"{key}={text}")
        if saved:
            _write(memory_dir() / user / "profile.json", profile)
            harness.mark("memory", f"Semantic · saved {', '.join(saved)}", "acted",
                         "written to profile.json: " + "; ".join(saved), memory="semantic", op="write", used=True,
                         agent="planner", file=f"{user}/profile.json")
        if rejected:
            harness.mark("guardrail", "Memory write guard · facts rejected", "blocked", "; ".join(rejected),
                         memory="semantic", op="write", used=False, agent="planner")

    # episodic --------------------------------------------------------
    def episodes(self, user: str) -> list[dict]:
        return _read(memory_dir() / user / "episodes.json", [])

    @_locked
    def record_turn(self, user: str, session: str, message: str, agents: list[str], tool_calls: list[dict]) -> dict:
        """Upsert this session's episode with what happened in the turn (rule-based, no LLM)."""
        episodes = self.episodes(user)
        ep = next((e for e in episodes if e["session"] == session), None)
        if ep is None:
            ep = {"session": session, "started": time.strftime("%Y-%m-%d %H:%M"), "asked": [], "agents": [],
                  "products": {}, "added": [], "orders": [], "returns_checked": []}
            episodes.append(ep)
        ep["updated"] = time.strftime("%Y-%m-%d %H:%M")
        ep["asked"] = (ep["asked"] + [message[:120]])[-6:]
        ep["agents"] = sorted(set(ep["agents"]) | set(agents))
        for call in tool_calls:
            out = call.get("output", "")
            if call["name"] in ("search_products", "compare_products", "get_product_details"):
                for pid, title in re.findall(r'"id":\s*"(B0[0-9A-Z]{8})",\s*"title":\s*"([^"]{1,70})', out)[:6]:
                    ep["products"][pid] = title
            elif call["name"] == "add_to_cart" and '"items"' in out:
                ep["added"].append(call["args"].get("product_id"))
            elif call["name"] == "checkout":
                ep["orders"] += re.findall(r"ORD-\d{4}", out)[:1]
            elif call["name"] == "check_return_eligibility":
                ep["returns_checked"].append(call["args"].get("order_id"))
        ep["products"] = dict(list(ep["products"].items())[-12:])
        ep["outcome"] = ("placed " + ", ".join(ep["orders"]) if ep["orders"] else
                         f"added {len(ep['added'])} item(s) to the cart" if ep["added"] else
                         "checked returns" if ep["returns_checked"] else
                         "browsed products" if ep["products"] else "chatted")
        _write(memory_dir() / user / "episodes.json", episodes[-50:])
        return ep

    def recall(self, user: str, query: str, exclude_session: str, k: int = 2, min_overlap: int = 0) -> list[dict]:
        """Past sessions ranked by keyword overlap with the query, then by recency. min_overlap=1 keeps only
        sessions that share a word with the query (used when the shopper did not ask about the past)."""
        q = _words(query)
        scored = []
        for i, ep in enumerate(self.episodes(user)):
            if ep["session"] == exclude_session:
                continue
            text = " ".join(ep["asked"]) + " " + " ".join(ep["products"].values()) + " " + ep.get("outcome", "") \
                + " " + ep.get("summary", "")
            score = len(q & _words(text))
            if score >= min_overlap:
                scored.append((score, i, ep))
        scored.sort(key=lambda s: (s[0], s[1]), reverse=True)
        return [ep for _, _, ep in scored[:k]]

    # chat log + consolidation ----------------------------------------
    def chat_log(self, user: str) -> list[dict]:
        return _read(memory_dir() / user / "chat_log.json", [])

    @_locked
    def log_exchange(self, user: str, session: str, message: str, reply: str) -> int:
        """Append one exchange (shopper message + reply). Returns how many exchanges wait for consolidation."""
        log = self.chat_log(user)
        log.append({"session": session, "shopper": message[:600], "assistant": reply[:600],
                    "at": time.strftime("%Y-%m-%d %H:%M"), "consolidated": False})
        _write(memory_dir() / user / "chat_log.json", log[-200:])
        return self.queued(user)

    def queued(self, user: str) -> int:
        return sum(1 for e in self.chat_log(user) if not e["consolidated"])

    @_locked
    def store_consolidation(self, user: str, count: int, summary: str) -> list[str]:
        """Mark the first `count` queued exchanges consolidated and put the summary on each of their sessions'
        episodes. Returns the sessions that got it."""
        log, done = self.chat_log(user), 0
        sessions: list[str] = []
        for e in log:
            if not e["consolidated"] and done < count:
                e["consolidated"], done = True, done + 1
                if e["session"] not in sessions:
                    sessions.append(e["session"])
        _write(memory_dir() / user / "chat_log.json", log)
        if summary.strip():
            episodes = self.episodes(user)
            for ep in episodes:
                if ep["session"] in sessions:
                    ep["summary"] = summary.strip()[:400]
            _write(memory_dir() / user / "episodes.json", episodes)
        return sessions

    # clearing --------------------------------------------------------
    @_locked
    def clear(self, user: str, kind: str) -> list[str]:
        """Empty one memory type for a shopper ("all" = every one). Returns the files emptied. Procedural memory
        is source in the repo (prompts/playbooks.json, skills/), so it is never cleared here."""
        kinds = list(CLEARABLE) if kind == "all" else [kind]
        for k in kinds:
            name, empty = CLEARABLE[k]
            _write(memory_dir() / user / name, empty)
        return [CLEARABLE[k][0] for k in kinds]

    # procedural ------------------------------------------------------
    def select_playbooks(self, agent: str, text: str, k: int = 4) -> list[tuple[dict, int]]:
        words = _words(text)
        scored = []
        for pb in self.playbooks:
            if "*" not in pb["agents"] and agent not in pb["agents"]:
                continue
            score = 100 if pb.get("always") else sum(1 for w in pb.get("when", []) if w in text.lower() or w in words)
            if score:
                scored.append((pb, score))
        scored.sort(key=lambda s: s[1], reverse=True)
        return scored[:k]


def episode_line(ep: dict, query: str = "") -> str:
    """One line per past session. Products that match the query (and items added to the cart) come first."""
    q = _words(query)
    ranked = sorted(ep["products"].items(), key=lambda kv: (kv[0] in ep["added"], len(q & _words(kv[1]))),
                    reverse=True)
    seen = "; ".join(f"{pid} {title[:50]}" + (" (added to cart)" if pid in ep["added"] else "")
                     for pid, title in ranked[:5])
    asked = " | ".join(a[:60] for a in ep["asked"][-2:])
    return f"{ep.get('updated', ep['started'])} · asked: {asked} · outcome: {ep['outcome']}" + (
        f" · products seen: {seen}" if seen else "") + (f" · summary: {ep['summary']}" if ep.get("summary") else "")


CONSOLIDATION_PROMPT = """You maintain the long-term memory of a shopping assistant. Read the conversation log and
return JSON only: {"facts": {...}, "summary": "..."}

facts: lasting facts the SHOPPER stated about themselves, using only these keys: budget_max (number), recipient,
preferred_brands, likes, dislikes, owns, size. Use the shopper's own words for the values. Leave out one-off details
(a single item's price limit, product ids, cart contents, order numbers). Most logs have few facts; {} is fine.
summary: one or two sentences on what happened across these exchanges (what they looked for, bought, asked about).

Conversation log:
"""


def parse_consolidation(text: str) -> tuple[dict, str]:
    match = re.search(r"\{.*\}", text, re.DOTALL)
    try:
        data = json.loads(match.group(0)) if match else {}
    except ValueError:
        data = {}
    facts = data.get("facts") if isinstance(data.get("facts"), dict) else {}
    return facts, str(data.get("summary") or "")

