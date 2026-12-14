"""Load past model calls from runs/*.jsonl into the LlmCall table.

python manage.py backfill_usage [--dry-run] [--since YYYY-MM-DD]

Each run's i-th model_call event matches its i-th LlmCall row (oldest first), so a call
already saved, live or by an earlier backfill, is never added twice. Old traces hold no
prompt text: the text fields stay blank unless the event has them.
"""

import datetime as dt
import json
from pathlib import Path
from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser
from django.utils import timezone

from agent.trace import RUNS_DIR
from agent.usage import SOURCE
from weather.usage_models import TEXT_FIELDS, LlmCall, save_calls


def _text(value: object) -> str:
    """A text field as stored: strings as they are, anything else as JSON."""
    return value if isinstance(value, str) else json.dumps(value, default=str)


def _row(event: dict) -> dict[str, Any]:
    """LlmCall fields for one model_call event; raises on a malformed event."""
    run_id = event["run_id"]
    # run_id starts with the run's local start time (agent/trace.py); t_ms is time since.
    started = timezone.make_aware(dt.datetime.strptime(run_id[:15], "%Y%m%d-%H%M%S"))
    cost, latency = event.get("est_cost_usd"), event.get("latency_ms")
    return {
        "source": SOURCE,
        "run_id": run_id[:40],
        "created_at": started + dt.timedelta(milliseconds=float(event.get("t_ms") or 0)),
        "model": str(event["model"])[:80],
        "input_tokens": int(event["input_tokens"]),
        "output_tokens": int(event["output_tokens"]),
        "est_cost_usd": None if cost is None else float(cost),
        "cost_basis": str(event.get("cost_basis") or "")[:40],
        "latency_ms": None if latency is None else float(latency),
        "stop_reason": str(event.get("stop_reason") or "")[:40],
        **{name: _text(event.get(name) or "") for name in TEXT_FIELDS},
    }


def read_calls(path: Path) -> tuple[dict[str, list[dict]], int]:
    """Rows per run_id from one trace file, in file order, and the number of bad lines."""
    runs: dict[str, list[dict]] = {}
    bad = 0
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if not line.strip():
            continue
        try:
            event = json.loads(line)
            if event.get("event") != "model_call":
                continue
            row = _row(event)
        except (ValueError, TypeError, KeyError, AttributeError):  # one bad line, not the file
            bad += 1
            continue
        runs.setdefault(row["run_id"], []).append(row)
    return runs, bad


class Command(BaseCommand):
    """Add an LlmCall row for every past model call in the run traces that has none yet."""

    help = "Backfill LlmCall rows from runs/*.jsonl (idempotent)"

    def add_arguments(self, parser: CommandParser) -> None:
        """Options: dry run, a start day, the traces folder and the database alias."""
        parser.add_argument("--dry-run", action="store_true", help="print counts, write nothing")
        parser.add_argument("--since", help="only runs started on or after YYYY-MM-DD")
        parser.add_argument("--runs-dir", default=str(RUNS_DIR), help="folder of *.jsonl traces")
        parser.add_argument("--database", default="default", help="database alias to write to")

    def handle(self, *args: Any, **opts: Any) -> None:
        """Read every trace, skip calls that already have rows, save the rest per run."""
        try:
            since = dt.date.fromisoformat(opts["since"]) if opts["since"] else None
        except ValueError as exc:
            raise CommandError("--since must be YYYY-MM-DD") from exc
        using, dry = opts["database"], opts["dry_run"]
        found = existing = created = bad = 0
        for path in sorted(Path(opts["runs_dir"]).glob("*.jsonl")):
            runs, file_bad = read_calls(path)
            bad += file_bad
            for run_id, rows in runs.items():
                if since and timezone.localdate(rows[0]["created_at"]) < since:
                    continue
                found += len(rows)
                have = LlmCall.objects.using(using).filter(run_id=run_id, source=SOURCE).count()
                existing += min(have, len(rows))
                todo = rows[have:]
                created += len(todo) if dry else save_calls(todo, using=using)
        verb = "would create" if dry else "created"
        self.stdout.write(
            f"model calls {found}, already saved {existing}, {verb} {created}, bad lines {bad}"
        )
