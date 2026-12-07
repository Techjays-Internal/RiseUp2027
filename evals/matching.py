"""Matching suite (offline, deterministic): does Forkcast pick the FoodData Central result that is
the same food as the query, or fall back to the model's estimate when none is?

Runs the production path, `NutritionClient.lookup`, with the HTTP call answered from recorded
search responses (evals/data/fdc_fixtures.json), so whatever matching rule forkcast.nutrition
has today is what gets scored.
"""

import asyncio
from collections import Counter

import httpx

from evals.paths import FDC_FIXTURES, MATCHING_CASES, read_json
from forkcast.nutrition import NutritionClient
from forkcast.store import Store

ESTIMATE = "estimate"


def load_cases() -> list[dict]:
    return read_json(MATCHING_CASES)["cases"]


def load_fixtures() -> dict[str, list[dict]]:
    return {q: entry["foods"] for q, entry in read_json(FDC_FIXTURES)["searches"].items()}


def kcal_of(food: dict) -> float | None:
    for n in food.get("foodNutrients", []):
        if str(n.get("nutrientNumber")) == "208" and str(n.get("unitName", "")).upper() == "KCAL":
            return float(n["value"])
    return None


async def _lookup(query: str, foods: list[dict]) -> dict:
    def answer(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"foods": foods})

    store = Store(":memory:")
    http = httpx.AsyncClient(transport=httpx.MockTransport(answer))
    try:
        client = NutritionClient(api_key="EVAL", store=store, http=http)
        # 100 g and a fallback of 100 kcal/100 g: only which food was picked matters here.
        return await client.lookup(query, 100, 100)
    finally:
        await http.aclose()
        store.conn.close()


def classify(expected, got: str | None) -> str:
    """correct | wrong_food (matched another food) | false_match (matched, should estimate) |
    missed (estimated, a candidate was the same food)."""
    if expected == ESTIMATE:
        return "correct" if got is None else "false_match"
    if got is None:
        return "missed"
    return "correct" if got in expected else "wrong_food"


def run(limit: int | None = None) -> dict:
    cases = load_cases()
    fixtures = load_fixtures()
    rows = []
    for case in cases[:limit] if limit else cases:
        foods = fixtures[case["fixture"]]
        res = asyncio.run(_lookup(case["query"], foods))
        got = res.get("matched_name") if res.get("source") == "fooddata_central" else None
        expected = case.get("expected")
        by_desc = {f["description"]: f for f in foods}
        row = {
            "id": case["id"],
            "query": case["query"],
            "fixture": case["fixture"],
            "tags": case.get("tags", []),
            "expected": expected,
            "got": got if got is not None else ESTIMATE,
            "got_kcal_per_100g": res.get("kcal_per_100g") if got is not None else None,
            "expected_kcal_per_100g": (
                kcal_of(by_desc[expected[0]])
                if isinstance(expected, list) and expected[0] in by_desc
                else None
            ),
            "why": case.get("why", ""),
            "outcome": "unlabelled" if expected is None else classify(expected, got),
        }
        rows.append(row)

    labelled = [r for r in rows if r["outcome"] != "unlabelled"]
    correct = sum(r["outcome"] == "correct" for r in labelled)

    def acc(subset):
        return round(sum(r["outcome"] == "correct" for r in subset) / len(subset), 3) if subset else None

    by_tag = {}
    for tag in sorted({t for r in labelled for t in r["tags"]}):
        subset = [r for r in labelled if tag in r["tags"]]
        by_tag[tag] = {"n": len(subset), "accuracy": acc(subset)}

    # Confusion: expected (a match / an estimate) against what happened.
    confusion = Counter()
    for r in labelled:
        want = "estimate" if r["expected"] == ESTIMATE else "match"
        confusion[f"{want} -> {r['outcome']}"] += 1

    return {
        "suite": "matching",
        "model": "offline",
        "metrics": {"accuracy": round(correct / len(labelled), 3) if labelled else 0.0},
        "summary": {
            "cases": len(rows),
            "labelled": len(labelled),
            "correct": correct,
            "replay_accuracy": acc([r for r in labelled if "replay" in r["tags"]]),
            "variant_accuracy": acc([r for r in labelled if "variant" in r["tags"]]),
            "outcomes": dict(Counter(r["outcome"] for r in rows)),
            "confusion": dict(sorted(confusion.items())),
            "by_tag": by_tag,
        },
        "failures": [r for r in labelled if r["outcome"] != "correct"],
        "unlabelled": [r["id"] for r in rows if r["outcome"] == "unlabelled"],
        "rows": rows,
    }


def to_markdown(result: dict) -> str:
    s = result["summary"]
    m = result["metrics"]
    lines = [
        "# Matching eval (offline)",
        "",
        "Does Forkcast pick the FoodData Central result that is the same food as the query, or fall",
        "back to the model's estimate when none is? Production `NutritionClient.lookup`, HTTP answered",
        "from recorded FDC searches (`evals/data/fdc_fixtures.json`).",
        "",
        f"**Accuracy: {m['accuracy']:.1%}** ({s['correct']} of {s['labelled']} labelled cases)",
        "",
        f"- Replays (the query is the recorded search, as in production): {_pct(s['replay_accuracy'])}",
        f"- Variants (another phrasing against a related real candidate list): {_pct(s['variant_accuracy'])}",
        "",
        "## Confusion",
        "",
        "| Expected -> outcome | Cases |",
        "|---|---|",
    ]
    lines += [f"| {k} | {v} |" for k, v in s["confusion"].items()]
    lines += ["", "## By tag", "", "| Tag | Cases | Accuracy |", "|---|---|---|"]
    lines += [f"| {t} | {v['n']} | {_pct(v['accuracy'])} |" for t, v in s["by_tag"].items()]
    lines += ["", "## Failures", ""]
    if not result["failures"]:
        lines.append("None.")
    else:
        lines += ["| Query | Candidates from | Expected | Got | kcal/100 g got vs expected | Why |"]
        lines += ["|---|---|---|---|---|---|"]
        for r in result["failures"]:
            exp = r["expected"] if r["expected"] == ESTIMATE else " / ".join(r["expected"])
            kcal = f"{_num(r['got_kcal_per_100g'])} vs {_num(r['expected_kcal_per_100g'])}"
            got = f"{r['got']} ({r['outcome']})"
            lines.append(f"| {r['query']} | {r['fixture']} | {exp} | {got} | {kcal} | {r['why']} |")
    lines += ["", "## All cases", "", "| Query | Outcome | Got |", "|---|---|---|"]
    lines += [f"| {r['query']} | {r['outcome']} | {r['got']} |" for r in result["rows"]]
    if result["unlabelled"]:
        lines += ["", f"Unlabelled (not scored): {', '.join(result['unlabelled'])}"]
    return "\n".join(lines) + "\n"


def _pct(x) -> str:
    return "n/a" if x is None else f"{x:.1%}"


def _num(x) -> str:
    return "-" if x is None else f"{x:.0f}"
