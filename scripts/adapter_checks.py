"""Log adapter checks: every input format, bad files, and the saved run the tools can read.

    python scripts/make_sample_inputs.py   # once: writes data/samples/
    python scripts/adapter_checks.py       # no LLM needed, a few seconds

Uploads are written to a temp folder (RUNDOCTOR_UPLOADS_DIR is not touched).
"""

import io
import json
import sys
import tempfile
import threading
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from rundoctor import adapter, config, tools  # noqa: E402

SAMPLES = config.ROOT / "data" / "samples"
results: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail) -> None:
    results.append((name, bool(ok), str(detail)))


def read(*names: str) -> list[tuple[str, bytes]]:
    return [(Path(n).name, (SAMPLES / n).read_bytes()) for n in names]


def main() -> int:
    if not SAMPLES.is_dir():
        print("Run python scripts/make_sample_inputs.py first.")
        return 1
    real_uploads = config.UPLOADS_DIR
    with tempfile.TemporaryDirectory() as tmp:
        config.UPLOADS_DIR = Path(tmp)
        try:
            run_checks()
        finally:
            config.UPLOADS_DIR = real_uploads

    width = max(len(n) for n, _, _ in results)
    for name, ok, detail in results:
        print(f"{'PASS' if ok else 'FAIL'}  {name:<{width}}  {detail[:110]}")
    failed = sum(not ok for _, ok, _ in results)
    print(f"\n{len(results) - failed}/{len(results)} passed")
    return 1 if failed else 0


def run_checks() -> None:
    # --- each format ---
    a = adapter.adapt(read("RUN-0007_run_folder.zip"))
    check("zip: run folder -> 7 steps, 7 screenshots, run summary",
          len(a.steps) == 7 and len(a.screenshots) == 7 and a.run_meta.get("status") == "FAILED"
          and not a.skipped, a.summary())

    a = adapter.adapt(read("RUN-0011_steps.csv", "RUN-0011_step_06.png"))
    s6 = a.steps.get(6, {})
    check("csv + png: 6 steps, screenshot on step 6", len(a.steps) == 6 and 6 in a.screenshots
          and s6.get("error_code") == "TIMEOUT", a.summary())
    check("csv: OCR value parsed back to a dict", isinstance(a.steps[2]["value"], dict),
          a.steps[2]["value"])

    a = adapter.adapt(read("RUN-0001_bot.log", "referral_scan.png"))
    check("log: key=value lines -> 7 steps, free text kept as notes",
          len(a.steps) == 7 and len(a.notes) == 1 and len(a.extra_images) == 1, a.summary())
    check("log: quoted values and OCR dict survive",
          isinstance(a.steps[2]["value"], dict) and a.steps[7]["message"].startswith("Member lookup"),
          f"{a.steps[2]['value']} | {a.steps[7]['message']}")

    pasted = (SAMPLES / "RUN-0007_pasted.txt").read_text()
    a = adapter.adapt([], pasted_text=pasted)
    check("pasted text: JSON lines -> 7 steps, comment kept", len(a.steps) == 7 and len(a.notes) == 1,
          a.summary())

    a = adapter.adapt([], pasted_text="the bot crashed after the dob field, no idea why")
    check("pasted text with no log structure -> kept as a note", not a.steps and len(a.notes) == 1,
          a.summary())

    # --- bad input: clear reasons, never an exception ---
    bad = adapter.adapt(read("bad/broken.json", "bad/empty.log", "bad/report.pdf", "bad/fake.png",
                             "bad/bad.zip"))
    reasons = " | ".join(bad.skipped)
    check("bad files: all 5 skipped with a reason, nothing usable",
          not bad.usable and len(bad.skipped) == 5 and "not valid JSON" in reasons
          and "empty" in reasons and "unsupported" in reasons
          and "not a readable image" in reasons and "not a valid zip" in reasons, reasons)

    a = adapter.adapt([("blob.log", b"\xff\xfe\x00\x81binary")])
    check("binary .log -> skipped, not text", a.skipped and "UTF-8" in a.skipped[0], a.skipped)

    # --- zip safety ---
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("../../escape/steps.json", json.dumps([{"step": 1, "action": "load_referral"}]))
        z.writestr("inner.zip", b"PK")
        z.writestr("__MACOSX/._steps.json", b"junk")
    a = adapter.adapt([("evil.zip", buf.getvalue())])
    check("zip: '../' names read by file name only, nested zip not opened, junk ignored",
          len(a.steps) == 1 and any("zip inside a zip" in s for s in a.skipped)
          and not any(Path(config.UPLOADS_DIR).parent.glob("escape")), a.summary())

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for i in range(adapter.MAX_ZIP_FILES + 1):
            z.writestr(f"f{i}.txt", "x")
    a = adapter.adapt([("many.zip", buf.getvalue())])
    check("zip: too many files -> refused", a.skipped and "too large" in a.skipped[0], a.skipped)

    # --- saved as a run the tools can read ---
    a = adapter.adapt(read("RUN-0001_bot.log", "referral_scan.png"))
    run_id = adapter.save_as_run(a)
    tl = tools.run_tool("get_timeline", {"run_id": run_id})
    check("save: upload becomes RUN-8NNN, tools read it",
          run_id.startswith("RUN-8") and len(tl.get("steps", [])) == 7
          and tl["final_error"]["step"] == 7, f"{run_id}: {tl.get('final_error')}")
    notes = tools.load_notes(run_id)
    ocr = next((n["untrusted_ocr_text"] for n in notes if "untrusted_ocr_text" in n), "")
    check("save: unplaced screenshot is OCR'd into a note", "Date of Birth" in ocr,
          ocr.splitlines()[:2])

    a = adapter.adapt(read("RUN-0011_steps.csv", "RUN-0011_step_06.png"))
    run_id = adapter.save_as_run(a)
    shot = tools.run_tool("get_screenshot_text", {"run_id": run_id, "step": 6})
    no_shot = tools.run_tool("get_screenshot_text", {"run_id": run_id, "step": 2})
    check("save: screenshot attached to its step, others marked missing",
          shot.get("available") and no_shot.get("available") is False,
          f"step 6: {shot.get('text', '')[:40]!r}; step 2: {no_shot.get('note', '')[:40]}")
    check("save: second upload gets the next ID", run_id != "RUN-8001", run_id)

    # Two tabs uploading at the same moment must not get the same run ID.
    small = adapter.adapt([], pasted_text="step=1 action=load_referral result=ok")
    ids: list[str] = []
    threads = [threading.Thread(target=lambda: ids.append(adapter.save_as_run(small)))
               for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    check("save: 8 uploads at once -> 8 different IDs", len(set(ids)) == 8, sorted(ids)[:3])


if __name__ == "__main__":
    sys.exit(main())
