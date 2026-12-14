"""Record FoodData Central search responses for the matching golden set.

    uv run python -m evals.record_fdc "chapati" "paratha"         # live API
    uv run python -m evals.record_fdc --import saved.json          # {query: [foods]} saved earlier

Each search is the same request Forkcast makes (POST /v1/foods/search, pageSize 25, the same
data types), trimmed to what the matching rule reads: fdcId, description, dataType and the
kcal/protein/fat/carbs nutrients. Uses FDC_API_KEY when set, otherwise the shared DEMO_KEY
(about 10-30 requests an hour per IP); it stops at the first HTTP 429.

A new search also gets an unlabelled case in matching_cases.json ("expected": null). Unlabelled
cases are listed in the report but not scored: label them by hand (the right description, or
"estimate" when no result is the same food) with a one-line "why".
"""

import argparse
import json
import os
import sys
from datetime import date

import httpx

from evals.paths import FDC_FIXTURES, MATCHING_CASES, read_json

FDC_SEARCH_URL = "https://api.nal.usda.gov/fdc/v1/foods/search"
DATA_TYPES = ["Survey (FNDDS)", "SR Legacy", "Foundation"]
PAGE_SIZE = 25
# protein, fat, carbs, energy (kcal), energy (kJ), Atwater general and specific energy (kcal):
# Foundation foods often carry only the Atwater values.
KEEP_NUTRIENTS = {"203", "204", "205", "208", "268", "957", "958"}


def trim(food: dict) -> dict:
    nutrients = [
        {
            "nutrientNumber": str(n.get("nutrientNumber")),
            "unitName": n.get("unitName"),
            "value": n.get("value"),
        }
        for n in food.get("foodNutrients", [])
        if str(n.get("nutrientNumber")) in KEEP_NUTRIENTS
    ]
    return {
        "fdcId": food.get("fdcId"),
        "description": food.get("description"),
        "dataType": food.get("dataType"),
        "foodNutrients": nutrients,
    }


def load_fixtures() -> dict:
    if FDC_FIXTURES.exists():
        return read_json(FDC_FIXTURES)
    return {
        "source": "USDA FoodData Central API, POST /v1/foods/search",
        "request": {"pageSize": PAGE_SIZE, "dataType": DATA_TYPES},
        "note": "Real search responses, trimmed to the fields forkcast.nutrition reads.",
        "searches": {},
    }


def save_fixtures(fixtures: dict) -> None:
    # One food per line: small diffs, still valid JSON.
    head = {k: v for k, v in fixtures.items() if k != "searches"}
    lines = ["{"]
    for k, v in head.items():
        lines.append(f"  {json.dumps(k)}: {json.dumps(v, ensure_ascii=False)},")
    lines.append('  "searches": {')
    searches = list(fixtures["searches"].items())
    for i, (query, entry) in enumerate(searches):
        lines.append(f"    {json.dumps(query)}: {{")
        lines.append(f'      "recorded": {json.dumps(entry["recorded"])},')
        lines.append('      "foods": [')
        foods = entry["foods"]
        for j, food in enumerate(foods):
            comma = "," if j < len(foods) - 1 else ""
            lines.append(f"        {json.dumps(food, ensure_ascii=False)}{comma}")
        lines.append("      ]")
        lines.append("    }" + ("," if i < len(searches) - 1 else ""))
    lines.append("  }")
    lines.append("}")
    FDC_FIXTURES.parent.mkdir(parents=True, exist_ok=True)
    FDC_FIXTURES.write_text("\n".join(lines) + "\n", encoding="utf-8")


def add_search(fixtures: dict, query: str, foods: list[dict], recorded: str) -> bool:
    if query in fixtures["searches"]:
        return False
    fixtures["searches"][query] = {"recorded": recorded, "foods": [trim(f) for f in foods]}
    return True


def save_cases(cases: dict) -> None:
    # One case per line, like the fixtures.
    lines = ["{"]
    for k, v in cases.items():
        if k == "cases":
            lines.append('  "cases": [')
            for i, c in enumerate(v):
                comma = "," if i < len(v) - 1 else ""
                lines.append(f"    {json.dumps(c, ensure_ascii=False)}{comma}")
            lines.append("  ],")
        else:
            lines.append(f"  {json.dumps(k)}: {json.dumps(v, ensure_ascii=False)},")
    lines[-1] = lines[-1].rstrip(",")
    lines.append("}")
    MATCHING_CASES.write_text("\n".join(lines) + "\n", encoding="utf-8")


def add_unlabelled_case(query: str) -> None:
    cases = read_json(MATCHING_CASES) if MATCHING_CASES.exists() else {"cases": []}
    if any(c["query"] == query and c["fixture"] == query for c in cases["cases"]):
        return
    case_id = "-".join(query.lower().split())
    cases["cases"].append(
        {"id": case_id, "query": query, "fixture": query, "tags": ["replay"], "expected": None, "why": ""}
    )
    pending = cases.get("pending", {}).get("queries")
    if pending and query in pending:
        pending.remove(query)
    save_cases(cases)


def record(queries: list[str]) -> int:
    from dotenv import find_dotenv, load_dotenv

    load_dotenv(find_dotenv(usecwd=True))
    key = os.environ.get("FDC_API_KEY") or "DEMO_KEY"
    fixtures = load_fixtures()
    added = 0
    with httpx.Client(timeout=30) as http:
        for q in queries:
            q = q.strip().lower()
            if q in fixtures["searches"]:
                print(f"have {q!r} already")
                continue
            resp = http.post(
                FDC_SEARCH_URL,
                headers={"X-Api-Key": key},
                json={"query": q, "pageSize": PAGE_SIZE, "dataType": DATA_TYPES},
            )
            if resp.status_code != 200:
                print(f"{q!r}: HTTP {resp.status_code}; stopping (use what we have)", file=sys.stderr)
                break
            foods = resp.json().get("foods", [])
            add_search(fixtures, q, foods, date.today().isoformat())
            add_unlabelled_case(q)
            added += 1
            print(f"{q!r}: {len(foods)} results")
            for f in foods:
                print(f"    {f.get('dataType', '')[:6]:6}  {f.get('description')}")
    save_fixtures(fixtures)
    return added


def import_file(path: str, recorded: str) -> int:
    raw = json.loads(open(path, encoding="utf-8").read())  # noqa: SIM115
    fixtures = load_fixtures()
    added = sum(add_search(fixtures, q.strip().lower(), foods, recorded) for q, foods in raw.items())
    save_fixtures(fixtures)
    return added


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("queries", nargs="*", help="food names to search for")
    p.add_argument("--import", dest="import_path", help="import saved raw responses {query: [foods]}")
    p.add_argument("--recorded", default=date.today().isoformat(), help="date for imported searches")
    args = p.parse_args(argv)
    if args.import_path:
        print(f"imported {import_file(args.import_path, args.recorded)} searches")
    if args.queries:
        print(f"recorded {record(args.queries)} searches")
    return 0


if __name__ == "__main__":
    sys.exit(main())
