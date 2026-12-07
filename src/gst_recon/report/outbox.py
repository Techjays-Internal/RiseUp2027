"""The approval gate: a report package waits in the outbox as PENDING until a person approves or rejects it.

The agent can only queue a package (`queue`). Changing its status takes `decide`, which only the CLI calls,
after a person types the confirmation (`python -m gst_recon.report --approve ID`). There is no sending
code at all: APPROVED means "a person checked it"; handing the files to the CA stays a human step.
Every queue, approval and rejection goes to outbox/audit.jsonl; approvals and rejections are also appended to
the run trace that queued the package (the agent logs the queue itself).
"""

import json
import time
import uuid
from pathlib import Path

from gst_recon.report.build import to_json
from gst_recon.report.export import summary_markdown, write_report

PENDING, APPROVED, REJECTED = "PENDING", "APPROVED", "REJECTED"


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S")


def audit(outbox: Path, event: dict, trace: str | None = None) -> None:
    line = json.dumps({"at": _now(), **event}) + "\n"
    outbox.mkdir(parents=True, exist_ok=True)
    with open(outbox / "audit.jsonl", "a") as f:
        f.write(line)
    if trace and Path(trace).exists():
        with open(trace, "a") as f:
            f.write(line)


def queue(report: dict, note: str, outbox: Path, run_id: str = "", trace: str = "") -> dict:
    """Write the package to outbox/<id>/ as PENDING. Never sends anything."""
    package_id = f"{report['period']}-{time.strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:4]}"
    folder = outbox / package_id
    write_report(report, folder)
    (folder / "summary.md").write_text(summary_markdown(report, note))
    (folder / "note.md").write_text(note + "\n")
    package = {
        "id": package_id,
        "status": PENDING,
        "period": report["period"],
        "to": "CA (no sending is built: a person hands over the files after approval)",
        "note": note,
        "itc": json.loads(to_json(report["itc"])),
        "run_id": run_id,
        "trace": trace,
        "history": [{"status": PENDING, "at": _now(), "by": "agent"}],
    }
    _save(folder, package)
    audit(outbox, {"type": "report_queued", "id": package_id, "status": PENDING})  # the agent logs it in its trace
    return package


def load(outbox: Path, package_id: str) -> dict:
    path = outbox / Path(package_id).name / "package.json"  # .name: an id cannot point outside the outbox
    if not path.exists():
        raise KeyError(f"No package '{package_id}' in {outbox}")
    return json.loads(path.read_text())


def decide(outbox: Path, package_id: str, approve: bool, by: str) -> dict:
    """PENDING -> APPROVED or REJECTED. A decided package cannot change again."""
    package = load(outbox, package_id)
    if package["status"] != PENDING:
        raise ValueError(f"Package {package_id} is already {package['status']}")
    package["status"] = APPROVED if approve else REJECTED
    package["history"].append({"status": package["status"], "at": _now(), "by": by})
    _save(outbox / package["id"], package)
    event = "report_approved" if approve else "report_rejected"
    audit(outbox, {"type": event, "id": package["id"], "status": package["status"], "by": by}, package["trace"])
    return package


def packages(outbox: Path) -> list[dict]:
    return [json.loads(p.read_text()) for p in sorted(outbox.glob("*/package.json"))]


def _save(folder: Path, package: dict) -> None:
    (folder / "package.json").write_text(json.dumps(package, indent=2))
