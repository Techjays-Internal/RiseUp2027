"""Context management: keep the checkpointed history bounded and each Q&A request within a budget.

History: each elder's `history` gains one DayRecord per day. Only the last HISTORY_DAYS are kept
(env SUKHAMANO_HISTORY_DAYS, default 30, never below MIN_HISTORY_DAYS), so the checkpoint stops
growing. The ladder looks at 7 days and get_week_history at most 14, so trimming never changes them.

`alerted` is not trimmed: it can only hold symptoms from the fixed list in extract.SYMPTOMS, so it
cannot grow without limit, and dropping a symptom from it would change the suggest_doctor rule.

Q&A budget: before each model call the request (messages + tool specs) is measured. There is no
tokenizer offline, so the raw estimate is characters / 4, rounded up, over the request's JSON. That
raw figure is about 5x low against what the backend bills, so it is calibrated:

    estimated = ceil(raw * 4/3) + 1420

Measured on demo/trace-eval-qa.jsonl (the claude command, the backend every Q&A call in the traces
used): 23 Q&A calls with a context line followed by the call's reported prompt_tokens. Raw estimates
380-609, prompt_tokens 1923-2233 on the 20 single-turn calls: a gap of 1541-1624 tokens (ratio
3.7-5.1, so a pure multiplier fits badly). A least-squares line gives prompt = 1.34 * raw + 1411; the
formula above is within -34..+12 tokens of all 20. The 1420 is the claude command's hidden system
prompt (the --json-schema reply instructions and its own preamble); the 4/3 is because this JSON
(short words, braces, numbers) packs closer to 3 characters a token than 4. The other 3 calls billed
2-3x (3947, 4064, 6298: the command took extra turns inside one call), which is why the reported
prompt_tokens are not fed back into the next estimate: one such reading would trim a normal question.
SubAPI made no successful call in the traces (unmeasured), and when it is down the claude command
answers, so the same calibration is used for every backend: it can only over-count, never under.

Over budget (env SUKHAMANO_QA_TOKEN_BUDGET, default 2752, calibrated tokens), the oldest tool results
are shortened first: a day list loses its oldest days, anything else is left out. Only if that is not
enough are the day lists in the latest batch of results shortened the same way (oldest days first,
marked "truncated", at least one day kept); the latest results are never left out, and the system prompt
and the question are never touched. The model asks for several lookups in one turn (live: 14 days, two
days and the alerts at once), so without that last step a long question could only be stopped. If it
still does not fit, the run stops honestly ("context_budget"). Why 2752 (2560 until week 3, raised by the
192 tokens the plain-words prompt lines and "not recorded" added, D-117, keeping the same three cases): a normal question bills
1923-2233 (the eval set, before the guard's prompt line added ~38), well under it; one 14-day get_week_history (the largest single lookup)
estimates up to 2590 with 2 symptoms a day (week-3 prompt), so it always fits on its own; one more day lookup
estimates 2698, still in; a 14-day account followed by two day lookups estimates 2806 before the fourth model call,
so a long run is trimmed. Live
(demo/trace-context-trim.jsonl): the first call estimated 1954 and billed 1951; the model then asked
for 14 days, Thursday, Wednesday and the alerts at once, 2651 estimated, so the 14-day list was cut.
"""

import json
import math
import os

from . import trace
from .ladder import WINDOW_DAYS

MIN_HISTORY_DAYS = max(WINDOW_DAYS, 14)  # 14 = tools.WeekArgs max days
DEFAULT_BUDGET = 2752
TOKENS_PER_RAW = 4 / 3  # measured: billed tokens per chars/4 token of request content
OVERHEAD = 1420  # measured: tokens the backend adds to every call (the claude command's hidden prompt)
OMITTED = {"truncated": True, "note": "older result left out to fit the context budget"}


def history_days() -> int:
    return max(int(os.getenv("SUKHAMANO_HISTORY_DAYS", "30")), MIN_HISTORY_DAYS)


def trim_history(history: list[dict], today: int) -> list[dict]:
    """Keep the days within history_days() of today (and any later day, which is never dropped)."""
    keep = history_days()
    return [d for d in history if d["day"] > today - keep]


def qa_budget() -> int:
    return int(os.getenv("SUKHAMANO_QA_TOKEN_BUDGET", str(DEFAULT_BUDGET)))


def estimate_tokens(messages: list[dict], tools: list[dict] | None = None) -> int:
    """Estimated tokens of a request: ceil(characters / 4) of its JSON (messages and tool specs)."""
    text = json.dumps({"messages": messages, "tools": tools or []}, ensure_ascii=False)
    return math.ceil(len(text) / 4)


def calibrate(raw: int) -> int:
    """Calibrated tokens for a raw chars/4 estimate: what the backend is expected to bill."""
    return math.ceil(raw * TOKENS_PER_RAW) + OVERHEAD


def fit(messages: list[dict], tools: list[dict] | None = None, name: str = "qa") -> tuple[list[dict], bool]:
    """Return (messages reduced to the budget if needed, whether they fit). Writes a "context" trace line."""
    budget = qa_budget()
    raw_before = estimate_tokens(messages, tools)
    before = tokens = calibrate(raw_before)
    msgs = [dict(m) for m in messages]
    last_assistant = max((i for i, m in enumerate(msgs) if m["role"] == "assistant"), default=len(msgs))
    results = [i for i, m in enumerate(msgs) if m["role"] == "tool"]
    for i in results:  # oldest first; the latest batch only as a last resort, and only its day lists
        if tokens <= budget:
            break
        try:
            data = json.loads(msgs[i]["content"])
        except (TypeError, json.JSONDecodeError):
            data = None
        # A day list loses its oldest days first (tools return days oldest -> newest).
        while tokens > budget and isinstance(data, dict) and len(data.get("days") or []) > 1:
            data = {**data, "days": data["days"][1:], "truncated": True}
            msgs[i]["content"] = json.dumps(data)
            tokens = calibrate(estimate_tokens(msgs, tools))
        if tokens > budget and i < last_assistant and len(json.dumps(OMITTED)) < len(msgs[i]["content"]):
            msgs[i]["content"] = json.dumps(OMITTED)
            tokens = calibrate(estimate_tokens(msgs, tools))
    fits = tokens <= budget
    trace.write("context", name, raw_tokens=raw_before, estimated_tokens=before, budget=budget,
                reduced=msgs != messages, raw_after=estimate_tokens(msgs, tools), tokens_after=tokens, fits=fits)
    return msgs, fits
