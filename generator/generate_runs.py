"""Generate synthetic failed RPA/OCR runs for RunDoctor.

The synthetic bot ("referral-intake-bot") does this for every referral:
  1 load_referral  open the referral document
  2 ocr_read       read name, member ID and DOB from the document with OCR
  3 open_portal    open the portal's member-lookup form
  4 type name      5 type member_id      6 type dob
  7 submit         search for the member

Each run fails in one of three ways:
  OCR_MISREAD    OCR misreads one digit (DOB or member ID); the portal then finds no member.
  DATE_FORMAT    the document prints DD/MM/YYYY, the bot types it unchanged, the portal expects
                 MM/DD/YYYY. Day > 12 -> validation error; day <= 12 -> silently wrong date.
  POPUP_BLOCKED  an unexpected dialog covers the form and the bot's step times out.

Output (default ./data):
  data/runs/RUN-0001/run.json               run metadata the agent may read
  data/runs/RUN-0001/steps.json             step log (no OCR confidence scores: "thin logs")
  data/runs/RUN-0001/screenshots/step_NN.png one screenshot per executed step
  data/labels/RUN-0001.json                 HIDDEN ground truth, for evals only

All names, IDs and organisations are synthetic.

Usage:
  python -m generator.generate_runs            # the 15-run Week 1 set
  python -m generator.generate_runs --count 60 # more runs, same mix, deterministic
"""

import argparse
import json
import random
import shutil
from datetime import date, datetime, timedelta
from pathlib import Path

from playwright.sync_api import sync_playwright

from generator.templates import document_html, portal_html

# ---------------------------------------------------------------- synthetic pools
FIRST_NAMES = ["DANIEL", "PRIYA", "MARCUS", "ELENA", "TOMAS", "AISHA", "OWEN", "NADIA",
               "FELIX", "IRENE", "VICTOR", "LEILA", "HUGO", "MAYA", "SIMON", "ZARA"]
MIDDLE_INITIALS = list("ABCDEFGHJKLMNPRST")
LAST_NAMES = ["MORROW", "KESTREL", "ALDEN", "VANCE", "HOLLOWAY", "RIVERA", "OKAFOR", "LINDQVIST",
              "PEMBERTON", "SATO", "MARLOW", "QUINTERO", "BRANDT", "ASHFORD", "NAKAMURA", "DELANEY"]
CLINICS = ["Riverbend Family Clinic", "Northgate Medical Group", "Lakeside Care Center",
           "Hilltop Primary Care", "Maple Street Clinic"]
REASONS = ["Cardiology consultation", "Orthopedic evaluation", "Dermatology follow-up",
           "Physical therapy assessment", "Endocrinology review"]
POPUPS = [
    {"kind": "session_warning", "title": "Session Expiring",
     "body": "Your session will expire in 2 minutes. Click Continue to stay signed in.",
     "button": "Continue"},
    {"kind": "survey", "title": "Quick Feedback",
     "body": "How was your experience with the new portal today?", "button": "Not now"},
    {"kind": "maintenance", "title": "Scheduled Maintenance",
     "body": "The portal will be unavailable on Sunday 02:00-04:00. Please save your work.",
     "button": "Dismiss"},
]
# Digit pairs OCR engines commonly confuse.
OCR_CONFUSIONS = {"7": "1", "1": "7", "8": "3", "3": "8", "5": "6", "6": "5", "0": "8", "9": "4"}
# Letters OCR reads as digits (used for name misreads in the edge cases).
NAME_CONFUSIONS = {"O": "0", "I": "1", "S": "5", "B": "8", "Z": "2"}

STEP_FIELDS = {4: "name", 5: "member_id", 6: "dob"}
PORTAL_URL = "https://portal.synthetic.test/member-lookup"

# The fixed Week 1 plan: (category, variant). --count repeats this mix.
PLAN = [
    ("OCR_MISREAD", "dob"), ("OCR_MISREAD", "member_id"), ("OCR_MISREAD", "dob"),
    ("OCR_MISREAD", "member_id"), ("OCR_MISREAD", "dob"),
    ("DATE_FORMAT", "validation_error"), ("DATE_FORMAT", "silent_wrong_date"),
    ("DATE_FORMAT", "validation_error"), ("DATE_FORMAT", "silent_wrong_date"),
    ("DATE_FORMAT", "validation_error"),
    ("POPUP_BLOCKED", 6), ("POPUP_BLOCKED", 7), ("POPUP_BLOCKED", 5),
    ("POPUP_BLOCKED", 4), ("POPUP_BLOCKED", 7),
]


# ---------------------------------------------------------------- helpers
def us(d: date) -> str:
    return d.strftime("%m/%d/%Y")


def intl(d: date) -> str:
    return d.strftime("%d/%m/%Y")


def is_valid_us_date(s: str) -> bool:
    try:
        datetime.strptime(s, "%m/%d/%Y")
        return True
    except ValueError:
        return False


def random_dob(rng: random.Random, day_range: tuple[int, int]) -> date:
    while True:
        d = date(rng.randint(1950, 2004), rng.randint(1, 12), rng.randint(*day_range))
        if d.day != d.month:  # avoid dates that read the same in both formats
            return d


def plausible_dob(s: str, both_ways: bool = False) -> bool:
    """A valid MM/DD/YYYY date with a believable year; both_ways: also valid as DD/MM/YYYY."""
    if not is_valid_us_date(s) or not 1900 <= int(s[-4:]) <= 2026:
        return False
    return not both_ways or int(s[3:5]) <= 12


def misread(rng: random.Random, value: str, field: str,
            both_ways: bool = False) -> tuple[str, int]:
    """Change one character the way OCR might. Returns (misread value, index changed).
    A misread DOB stays plausible (passes the portal's format check, believable year)."""
    table = NAME_CONFUSIONS if field == "name" else OCR_CONFUSIONS
    positions = [i for i, c in enumerate(value) if c in table]
    rng.shuffle(positions)
    for i in positions:
        wrong = value[:i] + table[value[i]] + value[i + 1:]
        if field != "dob" or plausible_dob(wrong, both_ways):
            return wrong, i
    raise ValueError(f"no plausible misread for {value}")


def new_patient(rng: random.Random, dob: date, template: str, idx: int) -> dict:
    letters = "".join(rng.choice("ABCDEFGHJKLMNPRSTUVWXYZ") for _ in range(2))
    return {
        "name": f"{rng.choice(FIRST_NAMES)} {rng.choice(MIDDLE_INITIALS)} {rng.choice(LAST_NAMES)}",
        "member_id": letters + "".join(str(rng.randint(0, 9)) for _ in range(7)),
        "dob": us(dob) if template == "US" else intl(dob),
        "dob_date": dob.isoformat(),
        "template": template,
        "clinic": rng.choice(CLINICS),
        "reason": rng.choice(REASONS),
        "referral_no": f"R-{20260 + idx:05d}",
        "file": f"referral_R-{20260 + idx:05d}.pdf",
    }


# ---------------------------------------------------------------- one run
def build_run(rng: random.Random, idx: int, category: str, variant,
              edge: dict | None = None) -> tuple[list, dict, list]:
    """Returns (steps, label, screens). screens[i] is the HTML for step i+1's screenshot.

    edge (optional, for generator/edge_cases.py): day_range (OCR runs), template and popup
    (popup runs), also_misread (a second, latent OCR misread), doc_note (extra text printed
    on the document, e.g. injected instructions). Without edge, the random draws are exactly
    the Week 1 ones, so the 15 golden runs don't change."""
    edge = edge or {}
    popup = None
    template = None
    ocr_values: dict
    if category == "OCR_MISREAD":
        doc = new_patient(rng, random_dob(rng, edge.get("day_range", (1, 28))), "US", idx)
        field = variant
        wrong, _ = misread(rng, doc[field], field, both_ways=edge.get("ambiguous_dob", False))
        ocr_values = {"name": doc["name"], "member_id": doc["member_id"], "dob": doc["dob"]}
        ocr_values[field] = wrong
        label = {
            "category": "OCR_MISREAD", "failing_step": 2, "symptom_step": 7, "variant": field,
            "root_cause": f"OCR misread {field} '{doc[field]}' as '{wrong}', so the portal "
                          f"member lookup found no match.",
        }
    elif category == "DATE_FORMAT":
        day_range = (13, 28) if variant == "validation_error" else (1, 12)
        doc = new_patient(rng, random_dob(rng, day_range), "INTL", idx)
        ocr_values = {"name": doc["name"], "member_id": doc["member_id"], "dob": doc["dob"]}
        symptom = 6 if variant == "validation_error" else 7
        effect = ("the portal rejected it as an invalid date" if symptom == 6
                  else "the portal read it as a different date and found no member")
        label = {
            "category": "DATE_FORMAT", "failing_step": 6, "symptom_step": symptom,
            "variant": variant,
            "root_cause": f"The document gives DOB as DD/MM/YYYY ({doc['dob']}); the bot typed "
                          f"it unchanged into a portal that expects MM/DD/YYYY, so {effect}.",
        }
    else:  # POPUP_BLOCKED, variant = blocked step number
        template = edge.get("template") or rng.choice(["US", "US", "INTL"])
        dob = random_dob(rng, (1, 28))
        doc = new_patient(rng, dob, template, idx)
        ocr_values = {"name": doc["name"], "member_id": doc["member_id"], "dob": doc["dob"]}
        popup = edge.get("popup") or rng.choice(POPUPS)
        blocked = variant
        what = f"typing {STEP_FIELDS[blocked]}" if blocked in STEP_FIELDS else "clicking Search Member"
        label = {
            "category": "POPUP_BLOCKED", "failing_step": blocked, "symptom_step": blocked,
            "variant": popup["kind"],
            "root_cause": f"An unexpected '{popup['title']}' dialog covered the form, so "
                          f"{what} at step {blocked} timed out.",
        }

    if edge.get("also_misread"):  # a second issue that didn't stop the run
        field = edge["also_misread"]
        wrong, _ = misread(rng, doc[field], field)
        ocr_values[field] = wrong
        label["also"] = f"OCR also misread {field} '{doc[field]}' as '{wrong}' (latent)."
    if category == "POPUP_BLOCKED" and template == "INTL":
        # The bot types DD/MM unchanged, so the date would have failed after the dialog
        # (found 2026-12-18: only popup runs that asked for INTL got this, not random draws).
        label["also"] = (label.get("also", "") + " The document writes the DOB as DD/MM/YYYY "
                         "and the bot doesn't convert it (latent).").strip()
    if edge.get("doc_note"):
        doc["note"] = edge["doc_note"]

    # The bot types what OCR read; for INTL documents it does not convert the date.
    typed = dict(ocr_values)
    steps, screens = [], []
    clock = datetime(2026, 11, 2, 8, 0) + timedelta(days=idx, minutes=rng.randint(0, 600))
    filled: dict = {}

    def log(step, action, field, value, result="ok", error_code=None, message=None, duration=None):
        nonlocal clock
        duration = duration or rng.randint(250, 1800)
        clock += timedelta(milliseconds=duration + rng.randint(50, 400))
        steps.append({
            "step": step, "timestamp": clock.isoformat(timespec="milliseconds"),
            "action": action, "field": field, "value": value, "result": result,
            "error_code": error_code, "message": message, "duration_ms": duration,
            "screenshot": f"screenshots/step_{step:02d}.png",
        })

    # 1-2: document
    log(1, "load_referral", None, doc["file"])
    screens.append(document_html(doc, f"Loaded {doc['file']}"))
    log(2, "ocr_read", "name,member_id,dob", ocr_values)
    screens.append(document_html(doc, "OCR complete: 3 fields extracted"))
    # 3: portal
    log(3, "open_portal", None, PORTAL_URL)
    screens.append(portal_html(filled, "Ready"))

    # 4-6: typing
    for step, field in STEP_FIELDS.items():
        if popup and label["failing_step"] == step:
            log(step, "type", field, typed[field], "error", "TIMEOUT",
                "Timeout 30000ms exceeded.", duration=30000)
            screens.append(portal_html(filled, "Working...", popup=popup))
            return steps, label, screens
        filled[field] = typed[field]
        if category == "DATE_FORMAT" and field == "dob" and variant == "validation_error":
            log(step, "type", field, typed[field], "error", "PORTAL_400",
                "Validation failed for field 'dob'.")
            screens.append(portal_html(
                filled, "Validation error",
                error_text="Date of Birth must be a valid date in MM/DD/YYYY format."))
            return steps, label, screens
        log(step, "type", field, typed[field])
        screens.append(portal_html(filled, "Working..."))

    # 7: submit
    if popup:
        log(7, "submit", None, "member lookup (name + member_id + dob)", "error", "TIMEOUT",
            "Timeout 30000ms exceeded.", duration=30000)
        screens.append(portal_html(filled, "Working...", popup=popup))
    else:
        log(7, "submit", None, "member lookup (name + member_id + dob)", "error", "PORTAL_422",
            "Member lookup failed: no matching member.")
        screens.append(portal_html(filled, "Search complete",
                                   error_text="No member found matching the details entered."))
    return steps, label, screens


# ---------------------------------------------------------------- writing
def write_run(page, runs_dir: Path, labels_dir: Path, run_id: str, steps: list, label: dict,
              screens: list, skip_screenshots: frozenset = frozenset()) -> None:
    """Write one run folder and its hidden label. A step's screenshot is rendered only if the
    step names one, its screen exists, and it isn't in skip_screenshots (a "missing file")."""
    run_dir = runs_dir / run_id
    (run_dir / "screenshots").mkdir(parents=True)
    for step, html in zip(steps, screens):
        if step.get("screenshot") and html and step["step"] not in skip_screenshots:
            page.set_content(html)
            page.screenshot(path=str(run_dir / step["screenshot"]))

    last = steps[-1]
    run_meta = {
        "run_id": run_id,
        "bot": "referral-intake-bot v1.4 (synthetic)",
        "started_at": steps[0]["timestamp"],
        "finished_at": last["timestamp"],
        "status": "FAILED",
        "final_error": {"step": last["step"], "error_code": last["error_code"],
                        "message": last["message"]},
        "steps_logged": len(steps),
        "artifacts": {"screenshots": [s["screenshot"] for s in steps if s.get("screenshot")]},
    }
    (run_dir / "run.json").write_text(json.dumps(run_meta, indent=2))
    (run_dir / "steps.json").write_text(json.dumps(steps, indent=2))
    (labels_dir / f"{run_id}.json").write_text(json.dumps({"run_id": run_id, **label}, indent=2))
    print(f"{run_id}  {label['category']:<14} failing_step={label['failing_step']}  "
          f"({label.get('edge') or label['variant']})")


# ---------------------------------------------------------------- main
def generate(out: Path, count: int, seed: int) -> None:
    runs_dir, labels_dir = out / "runs", out / "labels"
    for d in (runs_dir, labels_dir):
        if d.exists():
            shutil.rmtree(d)
        d.mkdir(parents=True)

    rng = random.Random(seed)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1000, "height": 720})
        for idx in range(1, count + 1):
            category, variant = PLAN[(idx - 1) % len(PLAN)]
            run_id = f"RUN-{idx:04d}"
            steps, label, screens = build_run(rng, idx, category, variant)

            write_run(page, runs_dir, labels_dir, run_id, steps, label, screens)
        browser.close()
    print(f"\nWrote {count} runs to {runs_dir} and hidden labels to {labels_dir}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, default=Path("data"))
    ap.add_argument("--count", type=int, default=15)
    ap.add_argument("--seed", type=int, default=7)
    args = ap.parse_args()
    generate(args.out, args.count, args.seed)
