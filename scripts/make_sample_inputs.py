"""Write sample inputs in every format the log adapter accepts, made from the synthetic runs.

    python scripts/make_sample_inputs.py      # writes data/samples/

Used for hand tests of the adapter and the UI (upload these files), and by adapter_checks.py.
All data is synthetic (copied from data/runs/).

  RUN-0007_run_folder.zip     a whole run folder, zipped (DATE_FORMAT)
  RUN-0011_steps.csv          the step log as CSV, with RUN-0011_step_06.png (POPUP_BLOCKED)
  RUN-0001_bot.log            key=value log lines and some free text, with referral_scan.png:
                              the document screenshot under a name with no step (OCR_MISREAD)
  RUN-0007_pasted.txt         text to paste into the UI (JSON lines plus a comment)
  bad/                        files that must give a clear message: broken.json, empty.log,
                              report.pdf, fake.png, bad.zip
"""

import csv
import io
import json
import shutil
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RUNS = ROOT / "data" / "runs"
OUT = ROOT / "data" / "samples"


def steps(run_id: str) -> list[dict]:
    return json.loads((RUNS / run_id / "steps.json").read_text())


def flat(value) -> str:
    return json.dumps(value) if isinstance(value, dict) else ("" if value is None else str(value))


def main() -> int:
    shutil.rmtree(OUT, ignore_errors=True)
    (OUT / "bad").mkdir(parents=True)

    # A zipped run folder
    with zipfile.ZipFile(OUT / "RUN-0007_run_folder.zip", "w") as z:
        for f in sorted((RUNS / "RUN-0007").rglob("*")):
            if f.is_file():
                z.write(f, Path("RUN-0007") / f.relative_to(RUNS / "RUN-0007"))

    # CSV + one screenshot
    cols = ["step", "timestamp", "action", "field", "value", "result", "error_code", "message",
            "duration_ms"]
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=cols)
    w.writeheader()
    for s in steps("RUN-0011"):
        w.writerow({c: flat(s.get(c)) for c in cols})
    (OUT / "RUN-0011_steps.csv").write_text(buf.getvalue())
    shutil.copy(RUNS / "RUN-0011" / "screenshots" / "step_06.png", OUT / "RUN-0011_step_06.png")

    # key=value log lines with free text, + a document screenshot with no step in its name
    lines = ["# referral-intake-bot v1.4 (synthetic) - run started", "connecting to portal ..."]
    for s in steps("RUN-0001"):
        kv = " ".join(f'{k}="{flat(s.get(k))}"' if " " in flat(s.get(k)) or '"' in flat(s.get(k))
                      else f"{k}={flat(s.get(k)) or 'null'}"
                      for k in ("step", "action", "field", "result", "error_code"))
        value = flat(s.get("value")).replace('"', '\\"')
        msg = flat(s.get("message"))
        lines.append(f'{s["timestamp"]} INFO {kv} value="{value}"' + (f' message="{msg}"' if msg else ""))
    lines.append("run finished with status FAILED")
    (OUT / "RUN-0001_bot.log").write_text("\n".join(lines) + "\n")
    shutil.copy(RUNS / "RUN-0001" / "screenshots" / "step_02.png", OUT / "referral_scan.png")

    # Text to paste: JSON lines plus a human comment
    pasted = ["Operator note: the bot failed on this referral this morning, log below."]
    pasted += [json.dumps({k: v for k, v in s.items() if k != "screenshot"}) for s in steps("RUN-0007")]
    (OUT / "RUN-0007_pasted.txt").write_text("\n".join(pasted) + "\n")

    # Files that must be rejected with a clear message
    (OUT / "bad" / "broken.json").write_text('[{"step": 1, "act')
    (OUT / "bad" / "empty.log").write_text("")
    (OUT / "bad" / "report.pdf").write_bytes(b"%PDF-1.4 not really")
    (OUT / "bad" / "fake.png").write_text("this is not an image")
    (OUT / "bad" / "bad.zip").write_bytes(b"PK not a zip")

    for f in sorted(OUT.rglob("*")):
        if f.is_file():
            print(f.relative_to(ROOT))
    return 0


if __name__ == "__main__":
    sys.exit(main())
