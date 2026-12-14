"""Loads a research eval suite: one JSON file naming a transcript corpus and cases."""
import json
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from standup_copilot.domain.entities.meeting_record import MeetingRecord
from standup_copilot.domain.entities.research_case import ResearchCase


@dataclass(frozen=True)
class ResearchSuite:
    corpus: list[MeetingRecord]
    today: date
    cases: list[ResearchCase]


def load_research_suite(path: Path, only: list[str] | None = None) -> ResearchSuite:
    """Corpus ``dir`` is relative to the suite file's project root (its grandparent's
    parent, i.e. the repo) or absolute; files are ``YYYY-MM-DD*.txt``."""
    path = Path(path)
    raw = json.loads(path.read_text(encoding="utf-8"))
    corpus_cfg = raw["corpus"]
    corpus_dir = Path(corpus_cfg["dir"])
    if not corpus_dir.is_absolute():
        corpus_dir = path.resolve().parents[2] / corpus_dir
    records = []
    for f in sorted(corpus_dir.glob("*.txt")):
        try:
            day = date.fromisoformat(f.stem[:10])
        except ValueError:
            continue
        records.append(MeetingRecord(
            meeting_slug=corpus_cfg["slug"], meeting_title=corpus_cfg.get("title", corpus_cfg["slug"]),
            meeting_date=day, transcript=f.read_text(encoding="utf-8")))
    if not records:
        raise ValueError(f"research corpus {corpus_dir} has no YYYY-MM-DD*.txt transcripts")
    cases = [ResearchCase.model_validate(c) for c in raw["cases"]]
    if only:
        unknown = set(only) - {c.id for c in cases}
        if unknown:
            raise ValueError(f"unknown case id(s): {', '.join(sorted(unknown))}")
        cases = [c for c in cases if c.id in only]
    return ResearchSuite(records, date.fromisoformat(raw["today"]), cases)
