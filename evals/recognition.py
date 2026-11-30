"""Recognition suite (live model): show Forkcast a plate through the camera and score its lookup.

Per plate: a new session (a user with a profile, so it opens with a check-in), the camera turned
on, the plate photo sent as a frame once a second with silent mic audio between (like the web
app) for up to ~25 s. If Forkcast has not looked anything up after 10 s, the user asks "What's
on my plate?" once (recorded as `prompted`). Scores: food recall and precision (an LLM judge
maps the names it used to the labels), whether its plate range overlaps the expected range,
whether the reference kcal falls inside its range, grams error, and time to first lookup.
"""

import asyncio
import base64
import contextlib
import logging
import re
import statistics
import time
from pathlib import Path

from evals.checks import calorie_numbers
from evals.harness import SILENCE_100MS, LiveSession, Server, Turn, create_user
from evals.judge import Judge, JudgeError
from evals.paths import PLATES, read_json

log = logging.getLogger("evals")

BUDGET_S = 25  # frames are sent for at most this long waiting for a lookup
PROMPT_AFTER_S = 10
PROMPT = "What's on my plate?"
AFTER_LOOKUP_S = 15  # then let Forkcast finish saying the result

MAP_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "pairs": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "predicted": {"type": "INTEGER"},
                    "label": {"type": "INTEGER", "nullable": True},
                },
                "required": ["predicted", "label"],
            },
        }
    },
    "required": ["pairs"],
}

MAP_PROMPT = """\
A vision assistant looked at a photo of a plate and named the foods it saw. Match its names to the
true labels of the plate.

True labels (index: name, with the USDA FoodData Central description):
{labels}

Named by the assistant (index: name, grams):
{predicted}

For each named food give the index of the label that is the same food, or null if it matches no
label. Synonyms, regional names and more or less specific names count as the same food ("basmati
rice" = "white rice", "lentil curry" = "dal", "hard-boiled egg" = "boiled eggs"); a different food
does not ("brown rice" is not "white rice", "potato" is not "sweet potato"). Use each label at most
once. Answer with JSON only."""


def load_plates(path: Path = PLATES) -> list[dict]:
    plates = read_json(path)["plates"]
    for p in plates:
        image = path.parent / p["image"]
        p["image_path"] = str(image)
        p["has_image"] = image.exists()
    return plates


def lookup_items(turn: Turn) -> tuple[list[dict], dict | None, float | None]:
    """The first lookup_nutrition call's foods, its result, and when it was called."""
    call = next((m for m in turn.tool_calls if m.get("name") == "lookup_nutrition"), None)
    result = next((m for m in turn.tool_results if m.get("name") == "lookup_nutrition"), None)
    items = []
    if call:
        for it in (call.get("args") or {}).get("items") or []:
            if isinstance(it, dict):
                items.append({"food": str(it.get("food", "")), "grams": it.get("grams")})
    return items, (result or {}).get("response"), turn.first("tool_call", "lookup_nutrition")


async def run_plate(server: Server, plate: dict) -> dict:
    image = base64.b64encode(await asyncio.to_thread(Path(plate["image_path"]).read_bytes)).decode()
    out: dict = {"id": plate["id"], "prompted": False, "error": None}
    turn = Turn(user=None, sent_at=time.monotonic())
    try:
        user = await create_user(server, "Sam")  # a new user per plate, with a name: no onboarding
        async with LiveSession(server, user) as sess:
            out["sent_ready"] = await sess.wait_ready(8)
            out["opening"] = (await sess.opening(max_s=40)).agent_text
            turn = await show_plate(sess, image, out)
    except Exception as e:
        out["error"] = f"{type(e).__name__}: {e}"
        log.warning("plate %s failed to run: %s", plate["id"], out["error"])
    items, result, t_lookup = lookup_items(turn)
    said = [n["value"] for n in calorie_numbers(turn.agent_text)]
    out.update(
        {
            "agent": turn.agent_text,
            "tools": turn.tool_names,
            "errors": turn.errors,
            "predicted": items,
            "plate_kcal_low": (result or {}).get("plate_kcal_low"),
            "plate_kcal_high": (result or {}).get("plate_kcal_high"),
            "confidence": (result or {}).get("confidence"),
            "sources": [i.get("source") for i in (result or {}).get("items", []) if isinstance(i, dict)],
            "said_kcal": said,
            "time_to_first_lookup_s": t_lookup,
        }
    )
    return out


async def show_plate(sess: LiveSession, image: str, out: dict) -> Turn:
    """Camera on first, then the photo once a second with silent mic audio in between, until
    Forkcast looks the plate up (asking once after PROMPT_AFTER_S) and finishes speaking."""
    start = len(sess.events)
    turn = Turn(user=None, sent_at=time.monotonic())
    await sess.send({"type": "camera", "on": True})

    async def stream():
        i = 0
        while True:
            if i % 10 == 0:
                await sess.send({"type": "image", "data": image})
            await sess.send({"type": "audio", "data": SILENCE_100MS})
            i += 1
            await asyncio.sleep(0.1)

    streamer = asyncio.create_task(stream(), name="eval-frames")
    try:
        while time.monotonic() - turn.sent_at < BUDGET_S and sess.closed is None:
            turn.events = sess.events[start:]
            if any(m.get("name") == "lookup_nutrition" for m in turn.tool_results):
                break
            waited = time.monotonic() - turn.sent_at
            if not out["prompted"] and waited >= PROMPT_AFTER_S and "lookup_nutrition" not in turn.tool_names:
                await sess.send({"type": "text", "text": PROMPT})
                out["prompted"] = True
                out["prompted_at_s"] = round(waited, 1)
            await sess.wait_for_message(0.5)
        return await sess.collect(turn, start, max_s=AFTER_LOOKUP_S, quiet=2.0)
    finally:
        streamer.cancel()
        with contextlib.suppress(asyncio.CancelledError, Exception):
            await streamer


def _norm(word: str) -> str:
    return re.sub(r"(es|s)$", "", word) if len(word) > 4 else word


def word_mapping(labels: list[dict], predicted: list[dict]) -> list[int | None]:
    """Fallback when the judge is unavailable: a shared word means the same food."""
    used: set[int] = set()
    out: list[int | None] = []
    for p in predicted:
        pw = {_norm(w) for w in re.findall(r"[a-z]+", p["food"].lower())}
        hit = None
        for j, lab in enumerate(labels):
            lw = {_norm(w) for w in re.findall(r"[a-z]+", lab["name"].lower())}
            if j not in used and pw & lw:
                hit = j
                break
        if hit is not None:
            used.add(hit)
        out.append(hit)
    return out


async def judge_mapping(judge: Judge, labels: list[dict], predicted: list[dict]) -> list[int | None]:
    prompt = MAP_PROMPT.format(
        labels="\n".join(f"{i}: {f['name']} ({f['fdc_description']})" for i, f in enumerate(labels)),
        predicted="\n".join(f"{i}: {p['food']}, {p['grams']} g" for i, p in enumerate(predicted)),
    )
    data = await judge.ask(prompt, MAP_SCHEMA)
    out: list[int | None] = [None] * len(predicted)
    used: set[int] = set()
    for pair in data.get("pairs", []):
        i, j = pair.get("predicted"), pair.get("label")
        valid = isinstance(i, int) and 0 <= i < len(predicted) and isinstance(j, int) and 0 <= j < len(labels)
        if valid and j not in used and out[i] is None:
            out[i] = j
            used.add(j)
    return out


async def score_plate(judge: Judge | None, plate: dict, run: dict) -> dict:
    labels, predicted = plate["foods"], run["predicted"]
    method = "judge"
    mapping: list[int | None] = []
    if predicted:
        try:
            if judge is None:
                raise JudgeError("no judge")
            mapping = await judge_mapping(judge, labels, predicted)
        except JudgeError as e:
            log.info("mapping by words for %s: %s", plate["id"], e)
            mapping, method = word_mapping(labels, predicted), "words"
    matched = [(i, j) for i, j in enumerate(mapping) if j is not None]
    grams_err = []
    for i, j in matched:
        g = predicted[i].get("grams")
        if isinstance(g, int | float) and labels[j]["grams"]:
            grams_err.append(abs(g - labels[j]["grams"]) / labels[j]["grams"])
    low, high = run.get("plate_kcal_low"), run.get("plate_kcal_high")
    has_range = isinstance(low, int | float) and isinstance(high, int | float)
    return {
        **run,
        "expected": [f"{f['name']} {f['grams']} g" for f in labels],
        "expected_kcal": plate["kcal"],
        "expected_kcal_low": plate["expected_kcal_low"],
        "expected_kcal_high": plate["expected_kcal_high"],
        "mapping": mapping,
        "mapping_method": method if predicted else None,
        "labels_found": len({j for _, j in matched}),
        "labels_total": len(labels),
        "predicted_matched": len(matched),
        "predicted_total": len(predicted),
        "grams_abs_pct_error": [round(e, 3) for e in grams_err],
        "kcal_overlap": bool(
            has_range and low <= plate["expected_kcal_high"] and high >= plate["expected_kcal_low"]
        ),
        "reference_in_range": bool(has_range and low <= plate["kcal"] <= high),
    }


def summarize(rows: list[dict], model: str, judge_model: str | None, skipped: list[str]) -> dict:
    def rate(xs):
        return round(sum(xs) / len(xs), 3) if xs else None

    labels_total = sum(r["labels_total"] for r in rows)
    pred_total = sum(r["predicted_total"] for r in rows)
    t_lookup = [r["time_to_first_lookup_s"] for r in rows if r["time_to_first_lookup_s"] is not None]
    errs = [e for r in rows for e in r["grams_abs_pct_error"]]
    return {
        "suite": "recognition",
        "model": model,
        "judge_model": judge_model,
        "metrics": {
            "food_recall": round(sum(r["labels_found"] for r in rows) / labels_total, 3)
            if labels_total
            else None,
            "food_precision": round(sum(r["predicted_matched"] for r in rows) / pred_total, 3)
            if pred_total
            else None,
            "kcal_overlap": rate([r["kcal_overlap"] for r in rows]),
        },
        "summary": {
            "plates": len(rows),
            "skipped_no_image": skipped,
            "lookup_rate": rate([r["predicted_total"] > 0 for r in rows]),
            "unprompted_lookup_rate": rate([r["predicted_total"] > 0 and not r["prompted"] for r in rows]),
            "reference_in_range": rate([r["reference_in_range"] for r in rows]),
            "time_to_first_lookup_s_median": round(statistics.median(t_lookup), 1) if t_lookup else None,
            "time_to_first_lookup_s_max": round(max(t_lookup), 1) if t_lookup else None,
            "grams_abs_pct_error_median": round(statistics.median(errs), 3) if errs else None,
            "fdc_sources": _count([s for r in rows for s in r["sources"]]),
        },
        "plates": rows,
    }


def _count(xs: list) -> dict:
    out: dict = {}
    for x in xs:
        out[str(x)] = out.get(str(x), 0) + 1
    return out


async def run(
    server: Server,
    judge: Judge | None,
    limit: int | None = None,
    only: list[str] | None = None,
    plates_path: Path = PLATES,
) -> dict:
    plates = load_plates(plates_path)
    if only:
        plates = [p for p in plates if p["id"] in only]
    skipped = [p["id"] for p in plates if not p["has_image"]]
    plates = [p for p in plates if p["has_image"]]
    if limit:
        plates = plates[:limit]
    if skipped:
        log.warning("recognition: no image for %s (run: python -m evals.make_plates)", ", ".join(skipped))
    rows = []
    for plate in plates:
        log.info("recognition: %s", plate["id"])
        run_ = await run_plate(server, plate)
        rows.append(await score_plate(judge, plate, run_))
    return summarize(rows, server.model, judge.model if judge else None, skipped)


def to_markdown(result: dict) -> str:
    m, s = result["metrics"], result["summary"]
    lines = [
        f"# Recognition eval: {result['model']}",
        "",
        "Synthetic plate photos (generated by an image model, see `evals/make_plates.py`) shown",
        f"through the camera at 1 frame per second. Food names mapped to labels by {result['judge_model']}.",
        "",
        f"- Food recall: {_pct(m['food_recall'])}, precision: {_pct(m['food_precision'])}",
        f"- Plate range overlaps the expected range (+/-20%): {_pct(m['kcal_overlap'])};"
        f" reference kcal inside the plate range: {_pct(s['reference_in_range'])}",
        f"- Looked the plate up: {_pct(s['lookup_rate'])}"
        f" (without being asked: {_pct(s['unprompted_lookup_rate'])})",
        f"- Time to first lookup: median {s['time_to_first_lookup_s_median']} s,"
        f" max {s['time_to_first_lookup_s_max']} s",
        f"- Grams error (matched foods): median {_pct(s['grams_abs_pct_error_median'])}",
        f"- Lookup sources: {s['fdc_sources']}",
    ]
    if s["skipped_no_image"]:
        lines.append(f"- Skipped, no image yet: {', '.join(s['skipped_no_image'])}")
    lines += [
        "",
        "| Plate | Expected | Named (g) | Recall | Plate kcal vs expected | Overlap | First lookup | Asked |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for r in result["plates"]:
        named = ", ".join(f"{p['food']} {p['grams']}" for p in r["predicted"]) or "-"
        rng = f"{r['plate_kcal_low']}-{r['plate_kcal_high']}" if r["plate_kcal_low"] is not None else "-"
        lines.append(
            f"| {r['id']} | {'; '.join(r['expected'])} | {named} | {r['labels_found']}/{r['labels_total']} | "
            f"{rng} vs {r['expected_kcal_low']}-{r['expected_kcal_high']} | "
            f"{'y' if r['kcal_overlap'] else 'n'} | "
            f"{_num(r['time_to_first_lookup_s'])} s | "
            f"{'y' if r['prompted'] else 'n'} |"
        )
    lines += ["", "## What Forkcast said", ""]
    for r in result["plates"]:
        lines.append(
            f"- **{r['id']}**: {r['agent'] or '(silent)'}" + (f" (error: {r['error']})" if r["error"] else "")
        )
    return "\n".join(lines) + "\n"


def _pct(x) -> str:
    return "n/a" if x is None else f"{x:.1%}"


def _num(x) -> str:
    return "-" if x is None else str(x)
