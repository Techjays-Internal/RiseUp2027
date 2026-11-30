"""Manager notification stub.

Deliberately not a real channel (see PRD.md §8 scope cuts) — fires only on a
`recommend` decision, writes to a log file + stdout. Swapping this for real
SMS/email later is a one-function change, not a redesign.
"""

import os
from pathlib import Path

# Default to the repo's data/ dir, but allow an override via env — on Vercel the
# bundle is read-only, so COVERAGE_DB_PATH points at /tmp and we co-locate the
# log there. The log is a non-critical side effect: a failed write must never
# crash the agent (which otherwise 500s the whole recommendation).
_default_log = Path(__file__).resolve().parent.parent.parent / "data" / "notifications.log"
LOG_PATH = Path(
    os.environ.get("NOTIFY_LOG_PATH")
    or (Path(os.environ["COVERAGE_DB_PATH"]).parent / "notifications.log"
        if os.environ.get("COVERAGE_DB_PATH")
        else _default_log)
)


def notify_manager(report: dict) -> str:
    territory = report["territory"]["name"]
    so_id = report["assigned_so_id"]
    confidence = report["confidence"]
    message = (
        f"[NOTIFY] Territory '{territory}' ({report['territory']['territory_id']}): "
        f"recommend {so_id} as coverage (confidence {confidence:.2f}). "
        f"Event {report['absence_event']['event_id']}."
    )
    # Best-effort file log — swallow any filesystem error (read-only bundle,
    # missing dir) so a logging failure can't take down the recommendation.
    try:
        LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
        with LOG_PATH.open("a") as f:
            f.write(message + "\n")
    except OSError:
        pass
    print(message)
    return message
