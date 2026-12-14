"""Builds the judge-agreement set: real claims from eval runs, some deliberately broken.

Real agent output is mostly correct, so a set of only real claims could not show that
the judge catches errors (and kappa would be undefined). A fixed share is corrupted in
one of three ways - another person as owner, a shifted date, an added fact - and the
answer key says which. The human labels blind; the key is only used afterwards to
report how many corrupted claims each side caught.
"""
import random
from dataclasses import dataclass
from datetime import date, timedelta

from standup_copilot.domain.entities.judge import JudgeItem

ADDED_FACTS = ("for the board review next quarter", "after the security audit is finished",
               "together with the marketing team", "to unblock the Berlin office")


@dataclass(frozen=True)
class ExtractionSource:
    case_id: str
    meeting_date: date
    transcript: str
    items: list[dict]  # accepted submit_extraction items (type, summary, owner, due_date, source_quote)


@dataclass(frozen=True)
class ResearchSource:
    case_id: str
    findings: list[dict]  # accepted submit_report findings: claim + citations (quote)


@dataclass(frozen=True)
class KeyEntry:
    item_id: str
    source: str  # case id
    corruption: str  # "" (real output) | "owner" | "date" | "added_fact"


def _line_of(transcript: str, quote: str) -> str:
    q = " ".join(quote.split()).casefold()
    for line in transcript.splitlines():
        if q and q in " ".join(line.split()).casefold():
            return line.strip()
    return quote


def _speakers(transcript: str) -> list[str]:
    names = []
    for line in transcript.splitlines():
        head = line.split(":", 1)[0].strip()
        if head and ":" in line and head not in names and len(head.split()) <= 2:
            names.append(head)
    return names


def _claim(item: dict) -> str:
    due = item.get("due_date")
    due_text = "" if due is None else f" Due: {due}."
    return f"{item['type']}: {item['summary']}. Owner: {item['owner']}.{due_text}"


def _corrupt(item: dict, how: str, transcript: str, rng: random.Random) -> dict | None:
    item = dict(item)
    if how == "owner":
        others = [s for s in _speakers(transcript) if s.casefold() not in item["owner"].casefold()]
        if not others:
            return None
        item["owner"] = rng.choice(others)
    elif how == "date":
        try:
            due = date.fromisoformat(item.get("due_date") or "")
        except ValueError:
            return None
        item["due_date"] = (due + timedelta(days=rng.choice((2, 3, 7)))).isoformat()
    else:
        item["summary"] = f"{item['summary'].rstrip('.')} {rng.choice(ADDED_FACTS)}"
    return item


def build_judge_set(extraction: list[ExtractionSource], research: list[ResearchSource],
                    size: int = 20, corrupt_share: float = 0.35,
                    seed: int = 7) -> tuple[list[JudgeItem], list[KeyEntry]]:
    rng = random.Random(seed)
    pool: list[tuple[str, str, str, dict | None, ExtractionSource | None]] = []
    for src in extraction:
        for item in src.items:
            evidence = (f"(meeting date {src.meeting_date.isoformat()})\n"
                        + _line_of(src.transcript, item.get("source_quote", "")))
            pool.append(("extraction", src.case_id, evidence, item, src))
    for src in research:
        for f in src.findings:
            evidence = "\n".join(c.get("quote", "") for c in f.get("citations", []))
            pool.append(("research", src.case_id, evidence, {"claim": f.get("claim", "")}, None))
    rng.shuffle(pool)
    chosen = pool[:size]
    n_corrupt = round(len(chosen) * corrupt_share)
    items, key = [], []
    kinds = ("owner", "date", "added_fact")
    for n, (kind, case_id, evidence, item, src) in enumerate(chosen, start=1):
        item_id = f"j{n:02d}"
        corruption = ""
        if kind == "extraction":
            payload = item
            if n <= n_corrupt:
                for how in rng.sample(kinds, len(kinds)):
                    broken = _corrupt(item, how, src.transcript, rng)
                    if broken is not None:
                        payload, corruption = broken, how
                        break
            claim = _claim(payload)
        else:
            claim = item["claim"]
            if n <= n_corrupt:
                claim, corruption = f"{claim.rstrip('.')}, {rng.choice(ADDED_FACTS)}.", "added_fact"
        items.append(JudgeItem(item_id, kind, evidence, claim))
        key.append(KeyEntry(item_id, case_id, corruption))
    # corrupted ones were the first n: shuffle the order so position gives nothing away
    order = list(range(len(items)))
    rng.shuffle(order)
    relabel = {items[i].id: f"j{k:02d}" for k, i in enumerate(order, start=1)}
    items = [JudgeItem(relabel[it.id], it.kind, it.evidence, it.claim)
             for it in (items[i] for i in order)]
    key = sorted((KeyEntry(relabel[e.item_id], e.source, e.corruption) for e in key),
                 key=lambda e: e.item_id)
    return items, key
