"""Files for the judge-agreement study, in evals/judge/.

* sheet.csv - the claims for the human to label (blind: no hint which are corrupted)
* answer-key.json - which claims were deliberately corrupted, and how
* judge-labels.json - the LLM judge's verdicts
* agreement.json - the result: accuracy, Cohen's kappa, confusion, corruptions caught
"""
import csv
import json
from dataclasses import asdict
from pathlib import Path

from standup_copilot.domain.entities.judge import JudgeItem, JudgeVerdict
from standup_copilot.domain.usecases.build_judge_set import KeyEntry

JUDGE_DIR = Path("evals/judge")
SHEET, KEY, JUDGED, RESULT = "sheet.csv", "answer-key.json", "judge-labels.json", "agreement.json"
FIELDS = ["id", "kind", "evidence", "claim", "your_label", "notes"]
_LABELS = {"s": "supported", "supported": "supported", "u": "unsupported",
           "unsupported": "unsupported"}


def write_sheet(directory: Path, items: list[JudgeItem], key: list[KeyEntry]) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    with (directory / SHEET).open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        for it in items:
            w.writerow({"id": it.id, "kind": it.kind, "evidence": it.evidence,
                        "claim": it.claim, "your_label": "", "notes": ""})
    (directory / KEY).write_text(json.dumps([asdict(k) for k in key], indent=2) + "\n")
    return directory / SHEET


def read_sheet(directory: Path) -> tuple[list[JudgeItem], dict[str, str]]:
    """The items, and the human labels filled in so far (S/U or the full words)."""
    items, human = [], {}
    with (directory / SHEET).open(newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            items.append(JudgeItem(row["id"], row["kind"], row["evidence"], row["claim"]))
            label = _LABELS.get((row.get("your_label") or "").strip().casefold())
            if label:
                human[row["id"]] = label
    return items, human


def write_verdicts(directory: Path, verdicts: list[JudgeVerdict]) -> None:
    (directory / JUDGED).write_text(json.dumps([asdict(v) for v in verdicts], indent=2) + "\n")


def read_verdicts(directory: Path) -> dict[str, str]:
    return {v["item_id"]: v["label"] for v in json.loads((directory / JUDGED).read_text())}


def read_key(directory: Path) -> dict[str, str]:
    return {k["item_id"]: k["corruption"] for k in json.loads((directory / KEY).read_text())}
