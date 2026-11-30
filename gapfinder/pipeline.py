"""Two-stage pipeline: extract commitments, then assess them against reality.

Each stage has two engines:
  * claude   — uses the Claude API (AI-assisted, the default when a key is set)
  * offline  — deterministic rules; works with no key or network, and is the
               baseline the AI results are compared against.
"""
from __future__ import annotations

import re
from pathlib import Path

from . import llm
from .prompts import (ASSESS_SYSTEM, EXTRACT_SYSTEM, assess_user_prompt,
                      extract_user_prompt)

COMMIT_CUES = re.compile(
    r"\b(will|shall|must|guarantee[sd]?|commit\w*|promis\w*|within|unlimited|"
    r"real[- ]time|integrat\w*|support\w*|deliver\w*|includ\w*|custom\w*|"
    r"migrat\w*|available|go-live|sso|single sign-on|hosted|24/7|24x7|"
    r"weeks?|months?|roadmap|offline|tablet|mobile|apps?|every|all|as much|as many|"
    r"instant\w*|no delay|\d+(\.\d+)?%)\b",
    re.IGNORECASE,
)
MEASURE = re.compile(r"(\d|%|\bweeks?\b|\bmonths?\b|\bdays?\b|\bhours?\b|\bby\b)", re.IGNORECASE)
VAGUE = re.compile(r"\b(unlimited|seamless\w*|best[- ]effort|as needed|fully|exactly|everything|"
                   r"roadmap|easy|should be fine)\b", re.IGNORECASE)
# Categories where an unmeasured promise is a real risk, not just a wording issue
MEASURE_REQUIRED = {"nfr", "timeline", "data"}
# Files written by our own team are context for the reviewer, never vendor commitments
INTERNAL_PREFIXES = ("delivery", "internal")


def load_documents(folder: Path) -> list[dict]:
    docs = []
    for path in sorted(folder.iterdir()):
        if path.suffix.lower() in {".md", ".txt"} and path.is_file():
            docs.append({"name": path.name, "text": path.read_text(encoding="utf-8")})
    if not docs:
        raise SystemExit(f"No .md or .txt files found in {folder}")
    return docs


# ---------------------------------------------------------------- extraction

def _split_sentences(text: str) -> list[str]:
    pieces: list[str] = []
    for line in text.splitlines():
        line = line.strip().lstrip("-*• ").strip()
        if not line or line.startswith("#"):
            continue
        pieces.extend(s.strip() for s in re.split(r"(?<=[.!?])\s+", line) if s.strip())
    return pieces


def _best_category(sentence: str, categories: list[dict]) -> str:
    lower = sentence.lower()
    best, best_hits = "functional", 0
    for cat in categories:
        hits = _keyword_hit(lower, cat["keywords"])
        if hits > best_hits:
            best, best_hits = cat["id"], hits
    return best


_SPEAKER = re.compile(r"^(we said|said|pre-sales said|it director asked whether|it director asked|asked|"
                      r"their ceo wants|they want)\s+", re.IGNORECASE)


def _topic(text: str) -> str:
    """A short, readable phrase for a commitment, used inside offline questions."""
    t = re.sub(r"^[A-Za-z][A-Za-z -]{1,20}:\s*", "", text)   # drop "Pricing: " style labels
    clauses = [p.strip() for p in re.split(r"[;,]", t) if p.strip()]
    t = max(clauses, key=len) if clauses else t               # keep the most substantive clause
    t = _SPEAKER.sub("", t.strip())
    return t[:80].rstrip(" .")


# Headings whose content is never a vendor commitment in offline mode
NON_COMMITMENT_HEADINGS = ("assumption", "background", "context", "next steps")


def extract_offline(docs: list[dict], categories: list[dict]) -> list[dict]:
    found = []
    for doc in docs:
        is_sow = doc["name"].lower().startswith("sow")
        in_skipped_section = False
        in_sow_section = False
        for raw in doc["text"].splitlines():
            stripped = raw.strip()
            if stripped.startswith("#"):
                heading = stripped.lstrip("#").strip().lower()
                in_skipped_section = any(h in heading for h in NON_COMMITMENT_HEADINGS)
                in_sow_section = is_sow and heading[:1] in {"2", "3", "4", "5"} or \
                    (is_sow and any(h in heading for h in ("scope", "service", "commercial")))
                continue
            if in_skipped_section:
                continue
            for sentence in _split_sentences(raw):
                # Every line in a SOW scope/service/commercial section is a commitment;
                # elsewhere (call notes) we need a commitment cue word to avoid noise.
                if not (in_sow_section or COMMIT_CUES.search(sentence)):
                    continue
                found.append({
                    "text": sentence.rstrip("."),
                    "source_doc": doc["name"],
                    "source_quote": sentence[:200],
                    "category": _best_category(sentence, categories),
                    "is_measurable": bool(MEASURE.search(sentence)),
                    "in_sow": in_sow_section,
                })
    return _number(found)


def _items_from_extraction(raw) -> list:
    """The two-pass prompt returns {"candidates", "commitments"}; older replies were a bare list."""
    if isinstance(raw, dict):
        return raw.get("commitments") or []
    return raw or []


def extract_claude(docs: list[dict], categories: list[dict]) -> list[dict]:
    raw = llm.ask_json(EXTRACT_SYSTEM, extract_user_prompt(docs, categories), max_tokens=6000)
    valid = {c["id"] for c in categories}
    cleaned = []
    for item in _items_from_extraction(raw):
        if not item.get("text"):
            continue
        item["category"] = item.get("category") if item.get("category") in valid else "functional"
        cleaned.append(item)
    return _number(add_backstop(cleaned, docs, categories))


# Words that mark two texts as the same promise. Longer words only, so "the" and "for" don't count.
def _content_words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", text.lower()) if len(w) > 3}


def _covered_by(candidate: dict, found: list[dict]) -> bool:
    """True if a model-found commitment already expresses this candidate (half its words shared)."""
    words = _content_words(candidate["text"] + " " + candidate["source_quote"])
    if not words:
        return True
    for item in found:
        other = _content_words(item.get("text", "") + " " + item.get("source_quote", ""))
        if other and len(words & other) / len(words) >= 0.5:
            return True
    return False


def add_backstop(model_items: list[dict], docs: list[dict], categories: list[dict]) -> list[dict]:
    """Recall backstop: add rule-found promises that the model did not report.

    The model's list is kept as the primary source. Each added item is marked found_by='backstop'
    so reviewers can see where it came from, and it is still judged by the model in step 2.
    """
    added = []
    for candidate in extract_offline(docs, categories):
        if not _covered_by(candidate, model_items):
            candidate["found_by"] = "backstop"
            added.append(candidate)
    for item in model_items:
        item.setdefault("found_by", "model")
    return model_items + added


def _number(items: list[dict]) -> list[dict]:
    for i, item in enumerate(items, 1):
        item["id"] = f"C-{i:03d}"
    return items


# ---------------------------------------------------------------- assessment

def _keyword_hit(text_lower: str, keywords: list[str]) -> int:
    # Leading word boundary only, so "migrat" still matches "migration" but "sso" won't match "associate"
    return sum(1 for kw in keywords if re.search(r"\b" + re.escape(kw), text_lower))


def assess_offline(commitments: list[dict], reality: dict, statuses: dict) -> list[dict]:
    results = []
    for c in commitments:
        text = c["text"].lower() + " " + c["source_quote"].lower()
        topic = _topic(c["text"])  # makes each question specific to its commitment
        result = {"id": c["id"], "reality_ref": None, "safer_wording": None,
                  "question_for_delivery": None}

        # 1. standing constraints win over everything
        constraint = next((k for k in reality["standing_constraints"]
                           if any(t in text for t in k["triggers"])), None)
        if constraint:
            result.update(status="conflict", reality_ref=constraint["id"],
                          rationale=constraint["statement"],
                          question_for_delivery=f"Is an exception or premium tier approved for: {topic}?",
                          safer_wording=f"Subject to the standard terms: {constraint['statement']}")
            results.append(result)
            continue

        # 2. best-matching capability
        best, best_hits = None, 0
        for cap in reality["capabilities"]:
            hits = _keyword_hit(text, cap["keywords"])
            if hits > best_hits:
                best, best_hits = cap, hits

        if best is None:
            status = "unverified"  # nothing on record; not a judgement that it is risky
            result.update(rationale="No capability on record covers this. Delivery must confirm.",
                          question_for_delivery=f"Can delivery confirm feasibility and effort for: {topic}?")
        elif best["status"] == "not_supported":
            status = "unsupported"
            result.update(reality_ref=best["id"], rationale=best["statement"],
                          question_for_delivery=f"Is {topic} scoped as a separate, priced project?",
                          safer_wording="Excluded from this SOW; available as a separately priced change.")
        elif best["status"] == "partial":
            status = "ambiguous"
            result.update(reality_ref=best["id"], rationale=best["statement"],
                          question_for_delivery=f"What limit or measure is agreed for: {topic}?",
                          safer_wording=f"Delivered as: {best['statement']}")
        else:  # supported
            needs_measure = c["category"] in MEASURE_REQUIRED and not c["is_measurable"]
            if needs_measure or VAGUE.search(c["text"]):
                status = "ambiguous"
                result.update(reality_ref=best["id"], rationale="Platform supports this, but the commitment is vague or unmeasured.",
                              question_for_delivery=f"What measurable definition of done applies to: {topic}?",
                              safer_wording=f"Delivered as: {best['statement']}")
            else:
                status = "covered"
                result.update(reality_ref=best["id"], rationale=best["statement"],
                              question_for_delivery=None, safer_wording=None)

        # Verbal-only promises are always a risk even when the platform supports them
        if not c["in_sow"] and status == "covered":
            status = "ambiguous"
            result["rationale"] = "Supported by the platform, but not written in the SOW."
            result["question_for_delivery"] = f"Should {topic} go into the SOW with acceptance criteria, or be dropped?"
            result["safer_wording"] = "Add to SOW scope with acceptance criteria, or state explicitly as out of scope."

        result["status"] = status
        results.append(result)
    return results


def assess_claude(commitments: list[dict], reality: dict, statuses: dict) -> list[dict]:
    out = llm.ask_json(ASSESS_SYSTEM, assess_user_prompt(commitments, reality), max_tokens=8000)
    return _clean_assessments(out, commitments, statuses)


def _clean_assessments(out, commitments: list[dict], statuses: dict) -> list[dict]:
    by_id = {r["id"]: r for r in out if isinstance(r, dict) and "id" in r}
    results = []
    for c in commitments:
        r = by_id.get(c["id"], {"status": "unverified",
                                "rationale": "The AI reviewer returned no result for this item.",
                                "question_for_delivery": "Please review manually."})
        if r.get("status") not in statuses:
            r["status"] = "unverified"
        if not c["in_sow"] and r["status"] == "covered":  # same verbal-promise rule as offline
            r["status"] = "ambiguous"
            r["rationale"] = (r.get("rationale") or "") + " Not written in the SOW."
        r["id"] = c["id"]
        results.append(r)
    return results


# ---------------------------------------------------------------- entry point

def run(docs: list[dict], categories_cfg: dict, reality: dict, engine: str, out_dir: Path | None = None) -> dict:
    categories = categories_cfg["categories"]
    statuses = categories_cfg["statuses"]
    use_claude = engine == "claude" or (engine == "auto" and llm.available())
    engine_used = "claude" if use_claude else "offline"

    external = [d for d in docs if not d["name"].lower().startswith(INTERNAL_PREFIXES)]
    internal = [d["name"] for d in docs if d not in external]

    if engine == "manual":
        commitments, assessments = manual_steps(external, categories, reality, statuses, out_dir)
        engine_used = "manual"
    elif use_claude:
        commitments = extract_claude(external, categories)
        assessments = assess_claude(commitments, reality, statuses)
    else:
        commitments = extract_offline(external, categories)
        assessments = assess_offline(commitments, reality, statuses)

    by_id = {a["id"]: a for a in assessments}
    rows = []
    for c in commitments:
        a = by_id.get(c["id"], {})
        rows.append({**c, **{k: a.get(k) for k in
                             ("status", "reality_ref", "rationale", "question_for_delivery", "safer_wording")}})

    counts = {s: 0 for s in statuses}
    for r in rows:
        counts[r["status"]] = counts.get(r["status"], 0) + 1
    total = len(rows) or 1
    risky = counts.get("unsupported", 0) + counts.get("conflict", 0)
    review = counts.get("ambiguous", 0) + counts.get("unverified", 0)
    # Handoff readiness: share of commitments that are clean (covered) with no risk flags
    readiness = round(100 * counts.get("covered", 0) / total)

    return {
        "engine": engine_used,
        "model": llm.model_name() if use_claude else None,
        "documents": [d["name"] for d in external],
        "internal_context": internal,
        "reality_version": reality.get("version"),
        "counts": counts,
        "totals": {"commitments": len(rows), "high_risk": risky, "needs_review": review},
        "readiness_pct": readiness,
        "commitments": rows,
        "questions": [f"[{r['id']}] {r['question_for_delivery']}" for r in rows
                      if r.get("question_for_delivery") and r["status"] != "covered"],
    }


# ---------------------------------------------------------------- manual mode
# For people without an API key: the AI steps are run in a normal Claude chat window.
# The tool writes each prompt to a file, you paste it in and save the JSON reply,
# then run the same command again. Two rounds: extract, then assess.

class ManualPending(Exception):
    """Raised when the tool is waiting for a pasted Claude reply."""


def _write_paste_file(path: Path, system: str, user: str) -> None:
    path.write_text(
        "PASTE EVERYTHING BELOW INTO A NEW CLAUDE CHAT (claude.ai), then save the JSON reply.\n"
        "Use sample or anonymised data only.\n\n"
        "==================== BEGIN PROMPT ====================\n"
        f"{system}\n\n{user}\n"
        "===================== END PROMPT =====================\n",
        encoding="utf-8",
    )


def manual_steps(external: list[dict], categories: list[dict], reality: dict,
                 statuses: dict, out_dir: Path | None):
    if out_dir is None:
        raise ValueError("manual mode needs an output folder")
    out_dir.mkdir(parents=True, exist_ok=True)
    reply1 = out_dir / "step1_extract_reply.json"
    reply2 = out_dir / "step2_assess_reply.json"

    if not reply1.exists():
        _write_paste_file(out_dir / "step1_extract_PASTE_ME.md", EXTRACT_SYSTEM,
                          extract_user_prompt(external, categories))
        raise ManualPending(
            f"Step 1 of 2: open {out_dir / 'step1_extract_PASTE_ME.md'}, paste it into Claude, "
            f"save the JSON reply as {reply1}, then run the command again.")

    valid = {c["id"] for c in categories}
    commitments = []
    for item in _items_from_extraction(llm.parse_json_loose(reply1.read_text(encoding="utf-8"))):
        if isinstance(item, dict) and item.get("text"):
            item["category"] = item.get("category") if item.get("category") in valid else "functional"
            commitments.append(item)
    commitments = _number(commitments)

    if not reply2.exists():
        _write_paste_file(out_dir / "step2_assess_PASTE_ME.md", ASSESS_SYSTEM,
                          assess_user_prompt(commitments, reality))
        raise ManualPending(
            f"Step 2 of 2: open {out_dir / 'step2_assess_PASTE_ME.md'}, paste it into Claude, "
            f"save the JSON reply as {reply2}, then run the command again.")

    assessments = _clean_assessments(llm.parse_json_loose(reply2.read_text(encoding="utf-8")),
                                     commitments, statuses)
    return commitments, assessments
