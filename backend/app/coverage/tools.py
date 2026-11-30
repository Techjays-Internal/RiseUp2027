"""Model-selected tools for the Coverage Agent.

Week-1 requirement: the LLM should *choose* when to gather evidence, not be
handed a pre-computed shortlist. These functions are the tools the model calls
(via OpenAI-style function calling, which Gemini-on-Vertex supports) to
investigate an absence event before it ranks anyone. Each has a declared JSON
input schema (OPENAI_TOOLS) so the model knows how to call it.

Every tool takes the sqlite connection as its first arg; the agent loop
(agent_loop.py) binds `conn` and dispatches by name, so the model only ever
sees the declared `parameters`.
"""

import json
import sqlite3

# Load at/above this fraction of max load => "overloaded".
MAX_LOAD = 10
CORE_WEIGHTS = {"product_match": 0.40, "proximity": 0.25, "load": 0.15, "performance": 0.20}


def _so_row(conn: sqlite3.Connection, so_id: str) -> sqlite3.Row | None:
    return conn.execute("SELECT * FROM sales_officers WHERE so_id = ?", (so_id,)).fetchone()


def get_territory_requirements(conn: sqlite3.Connection, territory_id: str) -> dict:
    """What a territory needs covered: its primary products, region, demand."""
    row = conn.execute("SELECT * FROM territories WHERE territory_id = ?", (territory_id,)).fetchone()
    if row is None:
        return {"error": f"no territory {territory_id}"}
    d = dict(row)
    return {
        "territory_id": d["territory_id"],
        "name": d["name"],
        "region_code": d["region_code"],
        "demand_tier": d["demand_tier"],
        "primary_products": json.loads(d["primary_products"]),
    }


def list_candidate_sos(conn: sqlite3.Connection, territory_id: str, exclude_so_id: str = "") -> dict:
    """List active Sales Officers who could cover the territory (basic profile
    only — call get_so_history / score_candidate for depth)."""
    rows = conn.execute(
        "SELECT so_id, name, home_region_code, certified_products, current_territory_id, "
        "current_load FROM sales_officers WHERE status = 'active' AND so_id != ?",
        (exclude_so_id,),
    ).fetchall()
    return {
        "candidates": [
            {
                "so_id": r["so_id"],
                "name": r["name"],
                "home_region_code": r["home_region_code"],
                "certified_products": json.loads(r["certified_products"]),
                "current_load": r["current_load"],
            }
            for r in rows
        ]
    }


def check_availability(conn: sqlite3.Connection, so_id: str) -> dict:
    """Is this SO free to take extra coverage right now?"""
    r = _so_row(conn, so_id)
    if r is None:
        return {"error": f"no SO {so_id}"}
    load = r["current_load"]
    return {
        "so_id": so_id,
        "status": r["status"],
        "current_load": load,
        "overloaded": load >= MAX_LOAD,
        "available": r["status"] == "active" and load < MAX_LOAD,
    }


def get_so_history(conn: sqlite3.Connection, so_id: str, skus: list[str] | None = None) -> dict:
    """An SO's recent performance, assessments and training — the evidence for
    whether they can sell a given product mix. Pass skus to focus it."""
    r = _so_row(conn, so_id)
    if r is None:
        return {"error": f"no SO {so_id}"}
    perf_q = "SELECT sku, visits_6mo, orders_6mo, revenue_6mo, avg_rating FROM so_performance WHERE so_id = ?"
    params: list = [so_id]
    if skus:
        perf_q += f" AND sku IN ({','.join('?' for _ in skus)})"
        params += skus
    perf = [dict(x) for x in conn.execute(perf_q, params).fetchall()]
    assess = [
        dict(x)
        for x in conn.execute(
            "SELECT sku, assessment_type, score, taken_on, evaluator_notes FROM so_assessments "
            "WHERE so_id = ? ORDER BY taken_on DESC LIMIT 3",
            (so_id,),
        ).fetchall()
    ]
    trainings = conn.execute(
        "SELECT COUNT(*) AS n FROM so_training_sessions WHERE so_id = ?", (so_id,)
    ).fetchone()["n"]
    return {
        "so_id": so_id,
        "name": r["name"],
        "certified_products": json.loads(r["certified_products"]),
        "performance": perf,
        "recent_assessments": assess,
        "training_sessions_completed": trainings,
    }


def score_candidate(conn: sqlite3.Connection, so_id: str, territory_id: str) -> dict:
    """Deterministic 0-1 fit score for an SO against a territory, broken into
    its components (product-match, proximity, load, performance). The model can
    use this as a sanity anchor; it still decides the final ranking."""
    so = _so_row(conn, so_id)
    terr = conn.execute("SELECT * FROM territories WHERE territory_id = ?", (territory_id,)).fetchone()
    if so is None or terr is None:
        return {"error": "unknown SO or territory"}
    primary = json.loads(terr["primary_products"])
    certified = set(json.loads(so["certified_products"]))
    product_match = (len(certified & set(primary)) / len(primary)) if primary else 0.0
    proximity = 1.0 if so["home_region_code"] == terr["region_code"] else 0.3
    load_score = max(0.0, 1.0 - so["current_load"] / MAX_LOAD)
    ratings = [
        x["avg_rating"]
        for x in conn.execute(
            f"SELECT avg_rating FROM so_performance WHERE so_id = ? AND sku IN "
            f"({','.join('?' for _ in primary) or 'NULL'})",
            (so_id, *primary),
        ).fetchall()
    ]
    performance = (sum(ratings) / len(ratings) / 5.0) if ratings else 0.0
    core = (
        CORE_WEIGHTS["product_match"] * product_match
        + CORE_WEIGHTS["proximity"] * proximity
        + CORE_WEIGHTS["load"] * load_score
        + CORE_WEIGHTS["performance"] * performance
    )
    return {
        "so_id": so_id,
        "product_match": round(product_match, 2),
        "proximity": round(proximity, 2),
        "load_score": round(load_score, 2),
        "performance": round(performance, 2),
        "core_score": round(core, 2),
    }


# ---- registry + OpenAI tool schemas -------------------------------------------------

TOOL_REGISTRY = {
    "get_territory_requirements": get_territory_requirements,
    "list_candidate_sos": list_candidate_sos,
    "check_availability": check_availability,
    "get_so_history": get_so_history,
    "score_candidate": score_candidate,
}

OPENAI_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "get_territory_requirements",
            "description": "Get the territory's primary products, region and demand tier — what needs covering.",
            "parameters": {
                "type": "object",
                "properties": {"territory_id": {"type": "string", "description": "e.g. TR-SO1"}},
                "required": ["territory_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_candidate_sos",
            "description": "List active Sales Officers who could cover the territory (basic profile).",
            "parameters": {
                "type": "object",
                "properties": {
                    "territory_id": {"type": "string"},
                    "exclude_so_id": {"type": "string", "description": "the absent SO to leave out"},
                },
                "required": ["territory_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "check_availability",
            "description": "Check whether an SO is active and not overloaded, so they can take extra coverage.",
            "parameters": {
                "type": "object",
                "properties": {"so_id": {"type": "string"}},
                "required": ["so_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_so_history",
            "description": "Get an SO's recent performance, assessments and training — evidence they can sell the product mix.",
            "parameters": {
                "type": "object",
                "properties": {
                    "so_id": {"type": "string"},
                    "skus": {"type": "array", "items": {"type": "string"}, "description": "optional SKUs to focus on"},
                },
                "required": ["so_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "score_candidate",
            "description": "Deterministic 0-1 fit score of an SO for a territory, broken into components.",
            "parameters": {
                "type": "object",
                "properties": {"so_id": {"type": "string"}, "territory_id": {"type": "string"}},
                "required": ["so_id", "territory_id"],
            },
        },
    },
]


def run_tool(conn: sqlite3.Connection, name: str, args: dict) -> dict:
    """Dispatch a model tool call. Unknown tool / bad args return an error dict
    the model can read and recover from, rather than raising."""
    fn = TOOL_REGISTRY.get(name)
    if fn is None:
        return {"error": f"unknown tool {name}"}
    try:
        return fn(conn, **args)
    except TypeError as exc:
        return {"error": f"bad arguments for {name}: {exc}"}
