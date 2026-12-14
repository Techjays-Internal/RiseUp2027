"""The golden set on disk: one case per line of `evals/cases.jsonl`."""

import pathlib

from utility_driven_rag_agent.gathering.domain import grading


def load_cases(path: pathlib.Path) -> list[grading.Case]:
    """Reads the golden set, one case per non-empty line.

    A missing file gives no cases: the page then offers none to pick.
    """
    if not path.is_file():
        return []
    lines = path.read_text("utf-8").splitlines()
    return [
        grading.Case.model_validate_json(line) for line in lines if line.strip()
    ]
