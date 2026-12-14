"""Context builder: decides what the model sees on every call. Retrieve → rank → resolve → assemble.

    retrieve  the session's messages · semantic facts and episodic recall (only when the retrieval gate is open;
              past sessions must share a word with the message unless it refers to the past) · procedural
              playbooks and skills (always) · the latest product list · the handoff task from the planner
    rank      playbooks by fit with the agent and task, past sessions by overlap and recency (top k)
    resolve   the current message beats stored facts (a price in the message overrides budget_max);
              fresh tool results beat old history (the latest product list is re-read from the tool result)
    assemble  stable system prompt first (cacheable), then one <context> block, then the conversation:
              the current turn in full, the last few turns with long tool outputs cut, older turns as a
              one-line-per-turn summary, so the window stays under CONTEXT_TOKENS however long the chat gets

The model never sees the raw history directly; the builder's report goes on the trace as a `context` span.
"""

import json
import os
import re

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage, ToolMessage

from app import harness
from app.memory import Memory, episode_line

CONTEXT_TOKENS = int(os.getenv("CONTEXT_TOKENS", "2500"))  # earlier turns (before the current one)
KEEP_TURNS = int(os.getenv("CONTEXT_TURNS", "3"))  # earlier turns kept word for word
OLD_TOOL_CHARS = 400  # tool output from earlier turns is cut to this
PAST_RE = re.compile(r"\b(last time|before|earlier|previous(ly)?|again|yesterday|last week|remember|"
                     r"i was looking|we talked|other day)\b", re.IGNORECASE)
PRICE_IN_MESSAGE = re.compile(r"(\$\s?\d+|\d+\s?(dollars|usd|bucks))", re.IGNORECASE)


def tokens(x) -> int:
    if isinstance(x, list):
        return sum(tokens(m) for m in x)
    text = x.content if isinstance(x, BaseMessage) else x
    extra = len(json.dumps(x.tool_calls)) if isinstance(x, AIMessage) and x.tool_calls else 0
    return (len(text if isinstance(text, str) else json.dumps(text)) + extra) // 4


def split_turns(messages: list) -> list[list]:
    turns: list[list] = []
    for m in messages:
        if isinstance(m, HumanMessage) or not turns:
            turns.append([])
        turns[-1].append(m)
    return turns


def latest_products(messages: list) -> list[dict]:
    """The most recent product list a tool returned (what 'the first one' refers to)."""
    for m in reversed(messages):
        if isinstance(m, ToolMessage) and m.name in ("search_products", "compare_products"):
            text = str(m.content)
            try:
                data = json.loads(text[text.index("{"): text.rindex("}") + 1])
                items = data.get("products") or (data.get("result") or {}).get("products") or []
                if items:
                    return [{"id": p["id"], "title": p["title"][:70], "price": p.get("price")} for p in items]
            except (ValueError, KeyError, TypeError, AttributeError):
                continue
    return []


def summarize(turns: list[list]) -> list[str]:
    lines = []
    for turn in turns:
        said = next((m.content for m in turn if isinstance(m, HumanMessage)), "")
        tools = [f"{c['name']}({json.dumps(c['args'])[:50]})" for m in turn if isinstance(m, AIMessage)
                 for c in m.tool_calls]
        reply = next((m.content for m in reversed(turn) if isinstance(m, AIMessage) and m.content
                      and not m.tool_calls), "")
        lines.append(f"Shopper: {str(said)[:100]} → tools: {', '.join(tools) or 'none'} → "
                     f"assistant: {str(reply)[:100]}")
    return lines


def shrink(turn: list) -> list:
    out = []
    for m in turn:
        if isinstance(m, ToolMessage) and len(str(m.content)) > OLD_TOOL_CHARS:
            m = m.model_copy(update={"content": str(m.content)[:OLD_TOOL_CHARS] + " …[cut by context builder]"})
        out.append(m)
    return out


class ContextBuilder:
    def __init__(self, memory: Memory):
        self.memory = memory

    def _retrieve(self, agent: str, state: dict, shopper: str, task: str) -> dict:
        run = harness.current()
        user, session = (run.user_id, run.session_id) if run else ("demo-shopper", "")
        # Retrieval gate (decided once per turn after the planner, see ShoppingAgent.retrieval_gate): closed means
        # the specialists get no semantic or episodic memory. Procedural playbooks and skills are rules, not
        # recall: they are always matched. The planner itself runs before the gate and sees what it always saw.
        gate = agent == "planner" or not run or run.gate is not False
        asks_past = bool(PAST_RE.search(shopper))
        facts = self.memory.facts(user) if gate else {}
        past = []
        if gate and (asks_past or agent != "planner"):
            past = self.memory.recall(user, shopper, session, min_overlap=0 if asks_past else 1)
        playbooks = self.memory.select_playbooks(agent, f"{task} {shopper}") if agent != "planner" else []
        resolved = []
        if "budget_max" in facts and PRICE_IN_MESSAGE.search(shopper):
            facts = {k: v for k, v in facts.items() if k != "budget_max"}
            resolved.append("budget_max from memory overridden by the price in this message")
        if run:
            run.memory_texts += [episode_line(e, shopper) for e in past]
        return {"facts": facts, "past": past, "playbooks": playbooks, "resolved": resolved, "query": shopper,
                "gate": gate, "asks_past": asks_past}

    def _history(self, messages: list) -> tuple[list, list, list[str], int]:
        """(earlier turns kept, current turn, summary lines of older turns, raw token count)."""
        turns = split_turns(messages)
        current, earlier = (turns[-1], turns[:-1]) if turns else ([], [])
        keep = [shrink(t) for t in earlier[-KEEP_TURNS:]] if KEEP_TURNS else []
        older = earlier[:len(earlier) - len(keep)]
        while keep and tokens([m for t in keep for m in t]) > CONTEXT_TOKENS:
            older.append(earlier[len(older)])
            keep.pop(0)
        return keep, current, summarize(older), tokens(messages)

    def _block(self, got: dict, products: list, summary: list[str], handoff: str, wrap_note: str | None) -> str:
        parts = []
        if handoff:
            parts.append(f"<handoff>\n{handoff}\n</handoff>")
        if got["facts"]:
            parts.append("<shopper_profile source=\"semantic memory\">\n" + "\n".join(
                f"- {k}: {v['value']} (said {v['said']})" for k, v in got["facts"].items()) + "\n</shopper_profile>")
        if got["past"]:
            parts.append("<past_sessions source=\"episodic memory\">\n" + "\n".join(
                f"- {episode_line(e, got['query'])}" for e in got["past"]) + "\n</past_sessions>")
        for pb, _ in got["playbooks"]:
            src = pb["source"] if pb.get("kind") == "skill" else "procedural memory"
            parts.append(f"<playbook id=\"{pb['id']}\" source=\"{src}\">\n" + "\n".join(
                f"- {s}" for s in pb["steps"]) + "\n</playbook>")
        if products:
            parts.append("<latest_products note=\"from the most recent tool result; 'the first one' = 1\">\n" + "\n".join(
                f"{i}. {p['id']} · {p['title']} · ${p['price']}" for i, p in enumerate(products, 1))
                + "\n</latest_products>")
        if summary:
            parts.append("<earlier_conversation note=\"older turns, summarised\">\n" + "\n".join(summary)
                         + "\n</earlier_conversation>")
        if got["resolved"]:
            parts.append("<resolved>\n" + "\n".join(f"- {r}" for r in got["resolved"]) + "\n</resolved>")
        if wrap_note:
            parts.append(f"<budget>\n{wrap_note}\n</budget>")
        return "<context built_by=\"harness\">\n" + "\n\n".join(parts) + "\n</context>" if parts else ""

    def for_specialist(self, agent: str, state: dict, static_prompt: str, system_fn,
                       wrap_note: str | None = None) -> list[BaseMessage]:
        messages = state["messages"]
        shopper = next((str(m.content) for m in reversed(messages) if isinstance(m, HumanMessage)), "")
        step, done = state.get("current") or {}, state.get("done") or []
        task = step.get("task", "")
        handoff = ""
        if step:
            handoff = f"Step {step.get('n', 1)} of {step.get('of', 1)} · your task: {task}"
            if done:
                handoff += "\nAlready done this turn: " + " | ".join(
                    f"{d['agent']}: {d.get('reply', '')[:160]}" for d in done)
        got = self._retrieve(agent, state, shopper, task)
        keep, current, summary, raw = self._history(messages)
        products = latest_products(messages)
        block = self._block(got, products, summary, handoff, wrap_note)
        final = [system_fn(static_prompt, block)] + [m for t in keep for m in t] + current
        self._report(agent, got, products, keep, summary, raw, tokens(final), current, block)
        return final

    def for_planner(self, messages: list) -> str:
        shopper = next((str(m.content) for m in reversed(messages) if isinstance(m, HumanMessage)), "")
        got = self._retrieve("planner", {}, shopper, "")
        keep, current, summary, raw = self._history(messages)
        lines = summary[-4:] + summarize(keep)
        parts = []
        if got["facts"]:
            parts.append("Shopper profile: " + "; ".join(f"{k}={v['value']}" for k, v in got["facts"].items()))
        if got["past"]:
            parts.append("Past sessions: " + " || ".join(episode_line(e, shopper) for e in got["past"]))
        if lines:
            parts.append("Earlier turns:\n" + "\n".join(lines))
        products = latest_products(messages)
        if products:
            parts.append("Latest products shown: " + "; ".join(f"{i}. {p['title'][:40]}" for i, p in
                                                                enumerate(products[:6], 1)))
        parts.append(f"Latest shopper message (plan this one):\n{shopper}")
        text = "\n\n".join(parts)
        self._report("planner", got, products, keep, summary, raw, tokens(text), current, text)
        return text

    def _report(self, agent, got, products, keep, summary, raw, final, current, block) -> None:
        run = harness.current()
        first = run is None or agent not in run.context_seen
        if run is not None:
            run.context_seen.add(agent)
        trimmed = bool(summary) or any("[cut by context builder]" in str(m.content) for t in keep for m in t)
        history = tokens(current) + tokens([m for t in keep for m in t]) + tokens("\n".join(summary))
        detail = (f"retrieve: {len(got['facts'])} profile facts · {len(got['past'])} past sessions · "
                  f"{len(got['playbooks'])} playbooks · {len(products)} latest products\n"
                  f"rank: playbooks {[pb['id'] for pb, _ in got['playbooks']] or '—'}\n"
                  f"resolve: {'; '.join(got['resolved']) or 'no conflicts'}\n"
                  f"assemble: current turn ({len(current)} msgs) + {len(keep)} earlier turns kept + "
                  f"{len(summary)} summarised · history ~{history:,} tokens (raw ~{raw:,}) · "
                  f"~{final:,} tokens in all with prompt + context block")
        name = f"Context builder · {agent}" + ("" if first else " (next call)")
        harness.mark("context", name, "acted" if trimmed else "pass", detail, tokens_before=raw, tokens_after=final,
                     block=block[:3000] if first else None)
        if not first:
            return
        # memory reads: one row per memory type, saying whether it was used for this agent and why
        user = run.user_id if run else "demo-shopper"
        facts, past, books = got["facts"], got["past"], got["playbooks"]
        closed = "the retrieval gate decided this turn needs no memory, so it was not loaded"
        if not got["gate"]:
            harness.mark("memory", f"Semantic · skipped by the retrieval gate ({agent})", "pass", closed,
                         memory="semantic", op="read", used=False, agent=agent, file=f"{user}/profile.json")
        else:
            harness.mark("memory", f"Semantic · read {len(facts)} fact{'s' * (len(facts) != 1)} → {agent}"
                         + (" (price in message beats budget_max)" if got["resolved"] else "") if facts else
                         f"Semantic · nothing saved yet ({agent})", "pass",
                         ("; ".join(f"{k}={v['value']} (said {v['said']})" for k, v in facts.items()) if facts else
                          "profile.json has no facts for this shopper yet")
                         + ("\n" + "; ".join(got["resolved"]) if got["resolved"] else ""),
                         memory="semantic", op="read", used=bool(facts), agent=agent, file=f"{user}/profile.json")
        if not got["gate"]:
            harness.mark("memory", f"Episodic · skipped by the retrieval gate ({agent})", "pass", closed,
                         memory="episodic", op="read", used=False, agent=agent, file=f"{user}/episodes.json")
        elif past or got["asks_past"]:
            harness.mark("memory", f"Episodic · recalled {len(past)} past session{'s' * (len(past) != 1)} → {agent}"
                         if past else f"Episodic · no past sessions found ({agent})", "pass",
                         "\n".join(episode_line(e, got["query"]) for e in past) or
                         "the shopper referred to the past, but no earlier session matched",
                         memory="episodic", op="read", used=bool(past), agent=agent, file=f"{user}/episodes.json")
        elif agent == "planner":
            harness.mark("memory", "Episodic · not needed (planner)", "pass",
                         "the message does not refer to an earlier session ('last time', 'before', 'again'…), "
                         "so past sessions are not loaded for planning", memory="episodic", op="read", used=False,
                         agent=agent, file=f"{user}/episodes.json")
        else:
            harness.mark("memory", f"Episodic · nothing relevant ({agent})", "pass",
                         "no earlier session shares a word with this message, and it does not refer to the past",
                         memory="episodic", op="read", used=False, agent=agent, file=f"{user}/episodes.json")
        if agent != "planner":
            harness.mark("memory", f"Procedural · {len(books)} playbook{'s' * (len(books) != 1)} → {agent}", "pass",
                         ", ".join(f"{pb['id']}{' (skill)' if pb.get('kind') == 'skill' else ''} (score {sc})" for pb, sc in books)
                         or "no playbook or skill matched",
                         memory="procedural", op="read", used=bool(books), agent=agent,
                         file="prompts/playbooks.json + skills/")


def system_message(provider: str):
    """Stable prompt first, per-call context block after it, so the stable part stays a cacheable prefix."""
    def build(static: str, dynamic: str) -> SystemMessage:
        if provider == "anthropic":
            blocks = [{"type": "text", "text": static, "cache_control": {"type": "ephemeral"}}]
            return SystemMessage(content=blocks + ([{"type": "text", "text": dynamic}] if dynamic else []))
        return SystemMessage(static + ("\n\n" + dynamic if dynamic else ""))
    return build
