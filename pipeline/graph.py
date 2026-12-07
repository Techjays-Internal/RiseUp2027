r"""The pipeline as a LangGraph graph, run in-process on this machine (no server, no cloud).

Per email:   mask -> guard -> keep/skip --skip--> END
                                     \--keep--> invoice --invoice--> END
                                                       \--other--> intent -> link -> END
             link: the tool-calling linking agent (agent/), only when a load store is configured; it proposes
             a load and never writes (a person confirms).
Per load:    classify every email (the graph above) -> summary of the kept emails -> restore names -> END

Masking is the first node and the guard the second, so no model node can be reached with unmasked text.
The Masker (placeholder -> real value) lives in the run's state, in memory only; only `restore` reads it.
"""

from __future__ import annotations

import time
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

from . import steps as S
from .llm import LocalLLM
from .mask import Masker, assert_masked, org_code


class EmailState(TypedDict, total=False):
    raw: dict            # {"date", "sender", "subject", "body", "files"}: stays on this machine
    masked: dict
    p_skip: float
    p_invoice: float
    p_new_load: float
    route: str
    ms: float
    link: dict           # linking agent: status, proposed load, reason, trace summary


class LoadState(TypedDict, total=False):
    emails: list[dict]
    rows: list[dict]
    summary_masked: dict
    summary_restored: dict
    summary_ms: int


def _cfg(config) -> tuple[LocalLLM, Masker, float]:
    c = config["configurable"]
    return c["llm"], c["masker"], c.get("keep_skip_threshold", 0.9)


# ---- per-email nodes --------------------------------------------------------------------------

def mask_node(s: EmailState, config) -> EmailState:
    _, mk, _ = _cfg(config)
    e = s["raw"]
    dom = (e.get("sender") or "").split("@")[-1].lower()
    return {"masked": {"date": e.get("date", ""), "sender": org_code(dom), "subject": mk.mask(e.get("subject", ""), dom),
                       "body": mk.mask(e.get("body", ""), dom), "files": [mk.mask(f, dom) for f in e.get("files") or []]},
            "ms": 0.0}


def guard_node(s: EmailState) -> EmailState:
    m = s["masked"]
    for t in (m["subject"], m["body"], *m["files"]):
        assert_masked(t)          # raises: the run stops before any model node
    return {}


def keep_skip_node(s: EmailState, config) -> EmailState:
    llm, _, _ = _cfg(config)
    m = s["masked"]
    x = f"{m['subject']} || {m['body']} || {' '.join('ext_' + f.rsplit('.', 1)[-1] for f in m['files'])} dom_{m['sender']}"
    p, u = S.keep_skip_llm(llm, x)
    return {"p_skip": round(p, 3), "ms": s["ms"] + u.ms}


def invoice_node(s: EmailState, config) -> EmailState:
    llm, _, _ = _cfg(config)
    m = s["masked"]
    p, u = S.invoice_llm(llm, {"subject": m["subject"], "files": m["files"], "own": m["body"]})
    return {"p_invoice": round(p, 3), "ms": s["ms"] + u.ms}


def intent_node(s: EmailState, config) -> EmailState:
    llm, _, _ = _cfg(config)
    m = s["masked"]
    p, u = S.intent_llm(llm, {"subject": m["subject"], "own": [m["body"]]})
    return {"p_new_load": round(p, 3), "ms": s["ms"] + u.ms,
            "route": "load: new load request" if p >= 0.5 else "load: existing load"}


def link_node(s: EmailState, config) -> EmailState:
    """Which open load is this email about? Runs the linking agent on the already-masked email."""
    c = config["configurable"]
    if not c.get("load_store"):
        return {}
    from agent import harness as H
    m = s["masked"]
    llm, mk, _ = _cfg(config)
    r = H.run_masked(m, llm, c["load_store"])
    return {"link": {"status": r.status, "load_id": r.load_id, "reason": mk.restore(r.reason),
                     "model_calls": r.model_calls, "tokens": r.prompt_tokens + r.completion_tokens,
                     "ms": r.ms, "guards": r.guards_fired}, "ms": s["ms"] + r.ms}


def after_keep_skip(s: EmailState, config) -> str:
    _, _, th = _cfg(config)
    return "skip" if s["p_skip"] >= th else "keep"


def after_invoice(s: EmailState) -> str:
    return "invoice" if s["p_invoice"] >= 0.5 else "other"


def build_email_graph():
    g = StateGraph(EmailState)
    g.add_node("mask", mask_node)
    g.add_node("guard", guard_node)
    g.add_node("keep_skip", keep_skip_node)
    g.add_node("invoice", invoice_node)
    g.add_node("intent", intent_node)
    g.add_node("link", link_node)
    g.add_node("skip_end", lambda s: {"route": "skip (noise)"})
    g.add_node("invoice_end", lambda s: {"route": "invoice path"})
    g.add_edge(START, "mask")
    g.add_edge("mask", "guard")
    g.add_edge("guard", "keep_skip")
    g.add_conditional_edges("keep_skip", after_keep_skip, {"skip": "skip_end", "keep": "invoice"})
    g.add_conditional_edges("invoice", after_invoice, {"invoice": "invoice_end", "other": "intent"})
    g.add_edge("intent", "link")
    for n in ("skip_end", "invoice_end", "link"):
        g.add_edge(n, END)
    return g.compile()


EMAIL_GRAPH = build_email_graph()


# ---- per-load nodes ---------------------------------------------------------------------------

def classify_node(s: LoadState, config) -> LoadState:
    rows = []
    for e in s["emails"]:
        r = EMAIL_GRAPH.invoke({"raw": e}, config)
        r["ms"] = round(r["ms"])
        rows.append(r)
    return {"rows": rows}


def summary_node(s: LoadState, config) -> LoadState:
    llm, _, _ = _cfg(config)
    kept = [r["masked"] for r in s["rows"] if r["route"].startswith("load")]
    if not kept:
        return {"summary_masked": {}, "summary_ms": 0}
    t0 = time.perf_counter()
    out, _ = S.summary_llm(llm, kept)
    return {"summary_masked": out, "summary_ms": round((time.perf_counter() - t0) * 1000)}


def restore_node(s: LoadState, config) -> LoadState:
    _, mk, _ = _cfg(config)
    return {"summary_restored": {k: mk.restore(v) for k, v in s["summary_masked"].items()}}


def build_load_graph():
    g = StateGraph(LoadState)
    g.add_node("classify", classify_node)
    g.add_node("summary", summary_node)
    g.add_node("restore", restore_node)
    g.add_edge(START, "classify")
    g.add_edge("classify", "summary")
    g.add_edge("summary", "restore")
    g.add_edge("restore", END)
    return g.compile()


LOAD_GRAPH = build_load_graph()


def run_load(emails: list[dict], llm: LocalLLM | None = None, keep_skip_threshold: float = 0.9,
             load_store=None) -> dict[str, Any]:
    """Run one load's emails. Returns rows, masked + restored summary, and the in-memory lookup table.
    With a load_store (agent.tools.LoadStore), each load email also gets a proposed load from the linking agent."""
    mk = Masker()
    cfg = {"configurable": {"llm": llm or LocalLLM(), "masker": mk, "keep_skip_threshold": keep_skip_threshold,
                            "load_store": load_store}}
    out = LOAD_GRAPH.invoke({"emails": emails}, cfg)
    return {**out, "lookup_table": mk.table}
