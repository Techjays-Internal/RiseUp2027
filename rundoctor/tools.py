"""The agent's three read-only tools, and the harness that calls them safely.

They read only RUNS_DIR/<run_id>/ (data/runs/ by default). They never touch data/labels/ (the
hidden answers). Each tool returns a plain dict that is safe to show to the model as JSON.

The graph never calls a tool function directly; it calls run_tool(), which
  1. validates the arguments against the tool's Pydantic schema,
  2. runs the tool with a timeout, and retries errors marked retryable (with backoff),
  3. never raises: any problem comes back as {"error": {code, message, hint, retryable}},
     so the model can read what went wrong and what to do instead.
"""

import json
import re
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout

import pytesseract
from PIL import Image, UnidentifiedImageError
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from . import config
from .config import OCR_TIMEOUT_S, TOOL_ATTEMPTS, TOOL_TIMEOUT_S
from .retry import with_retries

RUN_ID_RE = re.compile(r"^RUN-\d{4}$")

# What the portal expects. Used by the spec check in get_step and in the prompts.
PORTAL_SPEC = (
    "Portal member lookup: name as on the document; member_id = 2 capital letters + 7 digits; "
    "dob must be typed as MM/DD/YYYY. The lookup needs all three to match a member. "
    "Every bot step has a 30 s timeout."
)


class ToolError(Exception):
    """A tool problem the agent can act on.

    code: a stable name (STEP_NOT_FOUND, MALFORMED_LOG, OCR_TIMEOUT, ...)
    hint: what to do instead, in words the model can follow
    retryable: True only if the same call may work if tried again (e.g. a timeout)
    """

    def __init__(self, code: str, message: str, hint: str = "", retryable: bool = False):
        super().__init__(message)
        self.code, self.message, self.hint, self.retryable = code, message, hint, retryable

    def as_dict(self) -> dict:
        return {"code": self.code, "message": self.message, "hint": self.hint,
                "retryable": self.retryable}


# ---------------- tool input schemas ----------------

class RunArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    run_id: str = Field(pattern=r"^RUN-\d{4}$", description="Run ID, e.g. RUN-0007")


class StepArgs(RunArgs):
    step: int = Field(ge=1, le=99, description="A step number that appears in the run's log")


# ---------------- reading a run safely ----------------

class LogStep(BaseModel):
    """The minimum a step-log entry needs. Other fields are kept as they are."""
    model_config = ConfigDict(extra="allow")
    step: int
    action: str


def _run_dir(run_id: str):
    if not isinstance(run_id, str) or not RUN_ID_RE.match(run_id):
        raise ToolError("BAD_RUN_ID", f"'{run_id}' is not a valid run ID (expected RUN-NNNN).",
                        "Use the run ID given in the run profile.")
    for base in (config.RUNS_DIR, config.UPLOADS_DIR):  # stored runs, then operator uploads
        path = base / run_id
        if path.is_dir():
            return path
    raise ToolError("RUN_NOT_FOUND", f"Run {run_id} was not found in {config.RUNS_DIR.name}/ "
                    f"or {config.UPLOADS_DIR.name}/.", "Check the run ID.")


def run_folder(run_id: str):
    """The folder of a stored or uploaded run (for the UI's details view). Raises ToolError."""
    return _run_dir(run_id)


def _read_json(path, what: str):
    if not path.is_file():
        raise ToolError("RUN_DATA_MISSING", f"The run has no {path.name} ({what}).",
                        "This evidence doesn't exist; work with what else the run has, or answer "
                        "INSUFFICIENT_EVIDENCE.")
    try:
        return json.loads(path.read_text())
    except (json.JSONDecodeError, UnicodeDecodeError) as e:
        raise ToolError("MALFORMED_LOG", f"{path.name} is not valid JSON ({str(e)[:80]}).",
                        "The log can't be read; don't retry. Use other evidence or answer "
                        "INSUFFICIENT_EVIDENCE.")


def load_run(run_id: str) -> tuple[dict, list[dict]]:
    """Return (run metadata, step log). Malformed step entries are skipped, not fatal: the
    count and reasons are put in run["log_problems"] so the agent and the trace can see them."""
    path = _run_dir(run_id)
    run = _read_json(path / "run.json", "run metadata")
    raw = _read_json(path / "steps.json", "step log")
    if not isinstance(run, dict):
        raise ToolError("MALFORMED_LOG", "run.json is not a JSON object.",
                        "Use the step log instead.")
    if not isinstance(raw, list):
        raise ToolError("MALFORMED_LOG", "steps.json is not a list of steps.",
                        "The log can't be read; answer INSUFFICIENT_EVIDENCE unless other "
                        "evidence exists.")
    steps, problems = [], []
    for i, entry in enumerate(raw):
        try:
            steps.append({**entry, **LogStep.model_validate(entry).model_dump()})
        except (ValidationError, TypeError):
            problems.append(f"entry {i + 1} skipped: not a valid step (needs 'step' number and 'action')")
    run["log_problems"] = problems
    return run, steps


def load_notes(run_id: str) -> list[dict]:
    """Notes the log adapter kept from an upload (free text, screenshots of an unknown step),
    with the images read by OCR. Stored runs have none. Never raises."""
    try:
        path = _run_dir(run_id)
        notes = json.loads((path / "notes.json").read_text()) if (path / "notes.json").is_file() else []
    except (ToolError, json.JSONDecodeError, UnicodeDecodeError):
        return []
    out = []
    for n in notes if isinstance(notes, list) else []:
        if not isinstance(n, dict):
            continue
        if n.get("image") and ".." not in str(n["image"]):
            source = f"uploaded screenshot {n.get('source')} (step unknown)"
            try:
                text = _ocr(path / n["image"]).strip()
            except Exception as e:  # OCR missing, timeout, bad image: say so, carry on
                out.append({"source": source, "error": "could not read this image: "
                            f"{getattr(e, 'message', type(e).__name__)}"})
                continue
            out.append({"source": source, "untrusted_ocr_text": text} if text
                       else {"source": source, "note": "OCR found no text in this image"})
        elif n.get("text"):
            out.append({"source": f"uploaded text {n.get('source')}",
                        "untrusted_text": str(n["text"])})
    return out


def has_screenshot(run_id: str, step: dict) -> bool:
    """True only if the screenshot file really exists (the log may name a missing file)."""
    shot = step.get("screenshot")
    if not (isinstance(shot, str) and shot) or ".." in shot:
        return False
    try:
        return (_run_dir(run_id) / shot).is_file()
    except ToolError:
        return False


def _find_step(run_id: str, steps: list[dict], step: int) -> dict:
    for s in steps:
        if s["step"] == step:
            return s
    logged = ", ".join(str(s["step"]) for s in steps)
    if not logged:
        raise ToolError("STEP_NOT_FOUND", f"The log of {run_id} has no steps at all.",
                        "There is no step detail to read. Diagnose from the timeline, or answer "
                        "INSUFFICIENT_EVIDENCE.")
    raise ToolError("STEP_NOT_FOUND", f"Step {step} is not in the log of {run_id}.",
                    f"Logged steps are: {logged}. Call again with one of them.")


# ---------------- the tools ----------------

def get_timeline(run_id: str) -> dict:
    """Run status, final error and a one-line summary of every logged step."""
    run, steps = load_run(run_id)
    result = {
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
    if run["log_problems"]:
        result["log_problems"] = run["log_problems"]
    if not steps:
        result["note"] = ("The step log is empty: the bot recorded no steps, so the log alone "
                          "can't show where or why the run failed.")
    return result


def _date_notes(label: str, value) -> list[str]:
    m = re.fullmatch(r"(\d{2})/(\d{2})/(\d{4})", value if isinstance(value, str) else "")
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
        member_id = value.get("member_id")
        if member_id is not None and not re.fullmatch(r"[A-Z]{2}\d{7}", str(member_id)):
            notes.append(f"OCR member_id '{member_id}' does not match 2 letters + 7 digits.")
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
    s = _find_step(run_id, steps, step)
    return {**s, "has_screenshot": has_screenshot(run_id, s), "spec_check": spec_check(s)}


def _ocr(image_path) -> str:
    """Tesseract on one image, killed after OCR_TIMEOUT_S. Errors become ToolErrors."""
    try:
        with Image.open(image_path) as image:
            return pytesseract.image_to_string(image, timeout=OCR_TIMEOUT_S)
    except pytesseract.TesseractNotFoundError:
        raise ToolError("OCR_UNAVAILABLE", "Tesseract OCR is not installed or not on PATH.",
                        "Screenshots can't be read on this machine; diagnose from the logs and "
                        "say the screenshot could not be checked.")
    except (UnidentifiedImageError, OSError) as e:
        raise ToolError("SCREENSHOT_UNREADABLE", f"The screenshot file can't be opened as an "
                        f"image ({type(e).__name__}).",
                        "Treat this screenshot as unavailable.")
    except RuntimeError as e:  # pytesseract raises RuntimeError on its own timeout
        if "timeout" in str(e).lower():
            raise ToolError("OCR_TIMEOUT", f"OCR took longer than {OCR_TIMEOUT_S} s.",
                            "Try once more later; if it fails again treat the screenshot as "
                            "unavailable.", retryable=True)
        raise
    except pytesseract.TesseractError as e:
        raise ToolError("OCR_FAILED", f"Tesseract failed: {str(e)[:100]}",
                        "Treat this screenshot as unavailable.")


def ocr_bytes(data: bytes) -> str:
    """OCR an uploaded image (an operator's answer in the UI). Raises ToolError on failure."""
    import io
    return "\n".join(ln.strip() for ln in _ocr(io.BytesIO(data)).splitlines() if ln.strip())


def get_screenshot_text(run_id: str, step: int) -> dict:
    """OCR (Tesseract, local) of the screenshot stored for one step."""
    _, steps = load_run(run_id)
    s = _find_step(run_id, steps, step)
    if not has_screenshot(run_id, s):
        why = ("the log names a screenshot file that is missing" if s.get("screenshot")
               else "no screenshot was stored for this step")
        return {"run_id": run_id, "step": step, "available": False, "text": "",
                "note": f"No screenshot for step {step}: {why}. Don't ask for it again; "
                        "ask the operator for it or rely on the logs."}
    lines = [ln.strip() for ln in _ocr(_run_dir(run_id) / s["screenshot"]).splitlines()
             if ln.strip()]
    result = {"run_id": run_id, "step": step, "available": True, "text": "\n".join(lines)}
    if not lines:
        result["note"] = "OCR found no text in this screenshot (blank or unreadable image)."
    return result


# ---------------- tool registry and the safe caller ----------------

TOOLS = {
    "get_timeline": (get_timeline, RunArgs,
                     "All steps of the run, one line each, plus status and final error."),
    "get_step": (get_step, StepArgs,
                 "One step in full, with spec-check notes against the portal rules."),
    "get_screenshot_text": (get_screenshot_text, StepArgs,
                            "OCR text of the screenshot stored for one step."),
}


# RunDoctor is read-only: it diagnoses, it never writes, sends or deletes anything in the bot,
# the portal or the run's files. Only tools named here run without a person's confirmation.
# A tool that would change something (none exists today) must stay out of this set, and then
# run_tool() refuses it unless `confirm(name, args)` returns True (a person said yes in the UI).
READ_ONLY_TOOLS = frozenset({"get_timeline", "get_step", "get_screenshot_text"})


def tool_specs(names: list[str]) -> str:
    """Each tool's description and input JSON Schema, for the prompt."""
    lines = []
    for name in names:
        _, schema, desc = TOOLS[name]
        props = {k: {kk: vv for kk, vv in v.items() if kk != "title"}
                 for k, v in schema.model_json_schema()["properties"].items()}
        lines.append(f"- {name}: {desc} Input schema: {json.dumps(props)}")
    return "\n".join(lines)


_POOL = ThreadPoolExecutor(max_workers=4, thread_name_prefix="tool")


def _run_once(fn, args: dict, timeout_s: float) -> dict:
    """Run one tool call with a time limit. A hung call is abandoned, not waited for."""
    future = _POOL.submit(fn, **args)
    try:
        return future.result(timeout=timeout_s)
    except FutureTimeout:
        raise ToolError("TOOL_TIMEOUT", f"The tool did not answer within {timeout_s:g} s.",
                        "Try once more; if it times out again, use other evidence.",
                        retryable=True)


def run_tool(name: str, args: dict, on_retry=None, timeout_s: float = TOOL_TIMEOUT_S,
             confirm=None) -> dict:
    """Validate, run (with timeout and retries) and return a result dict. Never raises.
    A tool that is not read-only runs only if confirm(name, args) returns True."""
    if name not in TOOLS:
        return {"error": ToolError("UNKNOWN_TOOL", f"There is no tool called '{name}'.",
                                   f"Tools: {', '.join(TOOLS)}.").as_dict()}
    if name in config.disabled_tools():  # only in the evals' weakened-agent check
        return {"error": ToolError("TOOL_DISABLED", f"{name} is switched off.",
                                   "Don't call it again; use other evidence.").as_dict()}
    if name not in READ_ONLY_TOOLS and not (confirm and confirm(name, args)):
        return {"error": ToolError(
            "CONFIRMATION_REQUIRED", f"{name} is not read-only and no person confirmed it.",
            "RunDoctor only diagnoses. Don't take actions; describe the fix in 'fix' instead."
        ).as_dict()}
    fn, schema, _ = TOOLS[name]
    try:
        valid = schema.model_validate(args).model_dump()
    except ValidationError as e:
        problems = "; ".join(f"{'.'.join(map(str, err['loc'])) or 'input'}: {err['msg']}"
                             for err in e.errors())
        return {"error": ToolError("BAD_ARGUMENTS", f"Invalid input for {name}: {problems}.",
                                   f"Expected: {tool_specs([name])[2:]}").as_dict()}
    try:
        return with_retries(lambda: _run_once(fn, valid, timeout_s), attempts=TOOL_ATTEMPTS,
                            is_retryable=lambda e: isinstance(e, ToolError) and e.retryable,
                            on_retry=on_retry)
    except ToolError as e:
        return {"error": e.as_dict()}
    except Exception as e:  # a bug or a crash inside the tool: report it, don't crash the run
        return {"error": ToolError("TOOL_CRASHED", f"{name} failed unexpectedly "
                                   f"({type(e).__name__}: {str(e)[:100]}).",
                                   "Don't call it again with the same input; use other evidence."
                                   ).as_dict()}
