"""Where the eval data, reports and baseline live, and small JSON helpers."""

import json
from pathlib import Path

EVALS_DIR = Path(__file__).parent
DATA_DIR = EVALS_DIR / "data"
REPORTS_DIR = EVALS_DIR / "reports"
BASELINE = EVALS_DIR / "baseline.json"
FDC_FIXTURES = DATA_DIR / "fdc_fixtures.json"
MATCHING_CASES = DATA_DIR / "matching_cases.json"
POLICY_CASES = DATA_DIR / "policy_cases.json"
PLATES = DATA_DIR / "plates.json"
PLATES_DIR = DATA_DIR / "plates"


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
