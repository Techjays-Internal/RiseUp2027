"""What the model sees on each call (Week 2 Wednesday: context management).

Three places a fact can live:

1. System prompt (prompts.py): the same for every run. The bot's flow, the portal spec, the
   failure categories, the rules and the tool schemas.
2. Run profile (built here, sent with every call): cheap facts about THIS run that the model
   needs every time. Since Wednesday this includes a compact timeline of the step log, which
   replaces the get_timeline call that nearly every run made first (one model call saved).
3. Fetched on demand by tools: full detail of one step with its spec check (get_step) and the
   OCR text of a screenshot (get_screenshot_text). Only some runs need them, and they are big.

Long runs are kept small:
- the timeline keeps the start of the flow, every failed step, every OCR step and the steps just
  before the error; runs of uneventful "ok" steps in between become one summary line;
- each screenshot's OCR text is cut to OCR_TEXT_MAX_CHARS;
- when the evidence gets bigger than EVIDENCE_CHAR_BUDGET, the oldest log items are replaced by
  their one-line summary. Screenshot text and the newest items are kept in full.
"""

import json
from collections import Counter

LONG_RUN_STEPS = 12          # up to this many steps, the timeline is shown in full
KEEP_FIRST_STEPS = 3         # long runs: always show the first steps (document, OCR, portal)
KEEP_BEFORE_ERROR = 4        # long runs: and the steps just before the failed one
KEEP_ACTIONS = {"ocr_read"}  # long runs: and every step of these kinds
OCR_TEXT_MAX_CHARS = 1500    # one screenshot's OCR text (the document is ~400 chars)
EVIDENCE_CHAR_BUDGET = 12000 # all evidence, as JSON (~3k tokens)
KEEP_NEWEST_FULL = 2         # the newest evidence items are never shortened


def _line(e: dict) -> dict:
    """One timeline row, without empty fields (fewer tokens)."""
    row = {k: e.get(k) for k in ("step", "action", "field", "value", "result", "error_code",
                                 "message")}
    row = {k: v for k, v in row.items() if v is not None}
    if e.get("screenshot"):
        row["has_screenshot"] = True
    return row


def compact_timeline(events: list[dict]) -> list[dict]:
    """The step log as short rows. Long runs: uneventful middle steps become summary rows."""
    if len(events) <= LONG_RUN_STEPS:
        return [_line(e) for e in events]
    failed = [i for i, e in enumerate(events) if e.get("result") != "ok"]
    last_error = failed[-1] if failed else len(events) - 1
    keep = set(range(KEEP_FIRST_STEPS)) | set(failed)
    keep |= set(range(max(0, last_error - KEEP_BEFORE_ERROR), last_error + 1))
    keep |= {i for i, e in enumerate(events) if e.get("action") in KEEP_ACTIONS}
    keep |= set(range(last_error, len(events)))  # anything after the error

    rows, gap = [], []
    for i, e in enumerate(events):
        if i in keep:
            if gap:
                rows.append(_gap_row(gap))
                gap = []
            rows.append(_line(e))
        else:
            gap.append(e)
    if gap:
        rows.append(_gap_row(gap))
    return rows


def _gap_row(gap: list[dict]) -> dict:
    actions = Counter(e.get("action") for e in gap)
    return {"steps": f"{gap[0]['step']}-{gap[-1]['step']}", "omitted": len(gap),
            "all_ok": True,
            "actions": ", ".join(f"{a} x{n}" for a, n in actions.most_common()),
            "note": "shortened to save context; call get_step to read any of these in full"}


def cut_text(text: str, limit: int = OCR_TEXT_MAX_CHARS) -> str:
    if len(text) <= limit:
        return text
    return text[:limit] + f"\n[... {len(text) - limit} more characters cut to save context]"


def fit_evidence(evidence: list[dict], budget: int = EVIDENCE_CHAR_BUDGET) -> tuple[list[dict], int]:
    """Shorten the oldest log items until the evidence fits the budget.
    Returns (evidence to show, how many items were shortened). The state keeps the full items."""
    shown = list(evidence)
    shortened = 0
    for i in range(len(shown) - KEEP_NEWEST_FULL):
        if len(json.dumps(shown)) <= budget:
            break
        item = shown[i]
        if "data" in item and item.get("brief"):  # a log tool result: keep its one-line summary
            shown[i] = {"source": item["source"], "summary": item["brief"],
                        "note": "shortened to save context; the summary has the key facts"}
            shortened += 1
    return shown, shortened


def build_context(state: dict) -> tuple[str, dict]:
    """The user message for a model call, and stats for the trace."""
    profile = dict(state["profile"])
    profile["timeline"] = compact_timeline(state.get("events", []))
    evidence, shortened = fit_evidence(state.get("evidence", []))
    evidence = [{k: v for k, v in e.items() if k != "brief"} for e in evidence]  # brief: internal
    text = ("RUN PROFILE (with a compact timeline of the step log):\n" + json.dumps(profile, indent=1) +
            "\n\nEVIDENCE SO FAR:\n" + json.dumps(evidence, indent=1))
    stats = {"context_chars": len(text), "timeline_rows": len(profile["timeline"]),
             "steps_logged": len(state.get("events", [])), "evidence_items": len(evidence),
             "evidence_shortened": shortened}
    return text, stats
