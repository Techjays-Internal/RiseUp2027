"""The agent's three read-only tools.

They read only data/runs/<run_id>/. They never touch data/labels/ (the hidden answers).
Each returns a plain dict that is safe to show to the model as JSON.
"""

import json
import re

import pytesseract
from PIL import Image

from .config import RUNS_DIR

RUN_ID_RE = re.compile(r"^RUN-\d{4}$")

# What the portal expects. Used by the spec check in get_step and in the prompts.
PORTAL_SPEC = (
    "Portal member lookup: name as on the document; member_id = 2 capital letters + 7 digits; "
    "dob must be typed as MM/DD/YYYY. The lookup needs all three to match a member. "
    "Every bot step has a 30 s timeout."
)


class ToolError(Exception):
    """A tool problem the agent can act on (bad run ID, missing step, ...)."""


def _run_dir(run_id: str):
    if not isinstance(run_id, str) or not RUN_ID_RE.match(run_id):
        raise ToolError(f"'{run_id}' is not a valid run ID (expected RUN-NNNN).")
    path = RUNS_DIR / run_id
    if not path.is_dir():
        raise ToolError(f"Run {run_id} was not found in data/runs/.")
    return path


def load_run(run_id: str) -> tuple[dict, list[dict]]:
    """Return (run metadata, step log) for a run."""
    path = _run_dir(run_id)
    run = json.loads((path / "run.json").read_text())
    steps = json.loads((path / "steps.json").read_text())
    return run, steps


def has_screenshot(run_id: str, step: dict) -> bool:
    """True only if the screenshot file really exists (the log may name a missing file)."""
    shot = step.get("screenshot")
    return bool(shot) and (RUNS_DIR / run_id / shot).is_file()


def get_timeline(run_id: str) -> dict:
    """Run status, final error and a one-line summary of every logged step."""
    run, steps = load_run(run_id)
    return {
        "run_id": run_id,
        "status": run.get("status"),
        "final_error": run.get("final_error"),
        "steps": [
            {
                "step": s["step"],
                "action": s["action"],
                "field": s.get("field"),
                "value": s.get("value"),
                "result": s.get("result"),
                "error_code": s.get("error_code"),
                "message": s.get("message"),
                "duration_ms": s.get("duration_ms"),
                "has_screenshot": has_screenshot(run_id, s),
            }
            for s in steps
        ],
    }


def _date_notes(label: str, value: str) -> list[str]:
    m = re.fullmatch(r"(\d{2})/(\d{2})/(\d{4})", value or "")
    if not m:
        return [f"{label} '{value}' is not in NN/NN/YYYY form."]
    first, second = int(m.group(1)), int(m.group(2))
    if first > 12:
        return [f"{label} '{value}' is not a valid MM/DD/YYYY date (month {first} > 12); "
                "it looks like DD/MM/YYYY."]
    if second <= 12:
        return [f"{label} '{value}' is a valid MM/DD/YYYY date, but it would also be valid as "
                "DD/MM/YYYY, so the log alone can't tell which order the document used."]
    return [f"{label} '{value}' is a valid MM/DD/YYYY date."]


def spec_check(step: dict) -> list[str]:
    """Simple checks of one step against the portal spec. Facts only, no conclusions."""
    notes = []
    value = step.get("value")
    if step["action"] == "ocr_read" and isinstance(value, dict):
        if "dob" in value:
            notes += _date_notes("OCR dob", value["dob"])
        if "member_id" in value and not re.fullmatch(r"[A-Z]{2}\d{7}", value["member_id"]):
            notes.append(f"OCR member_id '{value['member_id']}' does not match 2 letters + 7 digits.")
        notes.append("The log has no OCR confidence scores; only the document screenshot can "
                     "confirm what the document really says.")
    if step["action"] == "type" and step.get("field") == "dob":
        notes += _date_notes("Typed dob", value)
    if step.get("error_code") == "TIMEOUT":
        notes.append("The step hit the 30 s timeout. The log does not say why (slow portal, "
                     "changed selector, or something covering the page).")
    if step.get("error_code") == "PORTAL_422":
        notes.append("'No matching member' means at least one of name/member_id/dob differs from "
                     "the member record; the log doesn't say which.")
    return notes


def get_step(run_id: str, step: int) -> dict:
    """Full detail of one step, plus spec-check notes."""
    _, steps = load_run(run_id)
    try:
        step = int(step)
    except (TypeError, ValueError):
        raise ToolError(f"step must be a number, got '{step}'.")
    for s in steps:
        if s["step"] == step:
            return {**s, "has_screenshot": has_screenshot(run_id, s), "spec_check": spec_check(s)}
    raise ToolError(f"Step {step} is not in the log of {run_id} (logged steps: "
                    f"{', '.join(str(s['step']) for s in steps)}).")


def get_screenshot_text(run_id: str, step: int) -> dict:
    """OCR (Tesseract, local) of the screenshot stored for one step."""
    _, steps = load_run(run_id)
    match = [s for s in steps if s["step"] == int(step)]
    if not match:
        raise ToolError(f"Step {step} is not in the log of {run_id}.")
    if not has_screenshot(run_id, match[0]):
        return {"run_id": run_id, "step": int(step), "available": False,
                "text": "", "note": "No screenshot was stored for this step."}
    image = Image.open(RUNS_DIR / run_id / match[0]["screenshot"])
    lines = [ln.strip() for ln in pytesseract.image_to_string(image).splitlines() if ln.strip()]
    return {"run_id": run_id, "step": int(step), "available": True, "text": "\n".join(lines)}


TOOLS = {
    "get_timeline": get_timeline,
    "get_step": get_step,
    "get_screenshot_text": get_screenshot_text,
}
