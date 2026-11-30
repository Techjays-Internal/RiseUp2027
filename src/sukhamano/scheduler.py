"""The agent's own clock (D-037): morning check-in, a follow-up if there is no reply, evening summary.

Turned on with SCHEDULE_ENABLED=true. Each job runs at most once a day, and only inside a 3-hour
window after its time, so starting the server at noon does not send a "good morning".
"""

import logging
import os
import threading
import time
from datetime import datetime, timedelta

log = logging.getLogger("sukhamano.scheduler")
WINDOW = timedelta(hours=3)


def config() -> dict:
    return {
        "check_in": os.getenv("CHECKIN_TIME", "08:00"),
        "evening": os.getenv("EVENING_TIME", "20:00"),
        "silence_after": timedelta(minutes=int(os.getenv("SILENCE_AFTER_MINUTES", "60"))),
    }


def _at(now: datetime, hhmm: str) -> datetime:
    h, m = map(int, hhmm.split(":"))
    return now.replace(hour=h, minute=m, second=0, microsecond=0)


def due_jobs(now: datetime, cfg: dict, done: set[str], replied_today: bool) -> list[str]:
    """Which jobs should run now. Pure, so the timing rules are tested without waiting."""
    jobs = []
    check_in, evening = _at(now, cfg["check_in"]), _at(now, cfg["evening"])
    if "check_in" not in done and check_in <= now < check_in + WINDOW:
        jobs.append("check_in")
    follow_up = check_in + cfg["silence_after"]
    if ("check_in" in done and "silence" not in done and not replied_today
            and follow_up <= now < check_in + WINDOW):
        jobs.append("silence")
    if "evening" not in done and evening <= now < evening + WINDOW:
        jobs.append("evening")
    return jobs


def tick(now: datetime, done_by_day: dict[str, set[str]]) -> list[str]:
    """Run whatever is due today and remember it. Returns the jobs that ran."""
    from .runtime import elder_thread, replied_today, run, today

    done = done_by_day.setdefault(now.date().isoformat(), set())
    ran = []
    for job in due_jobs(now, config(), done, replied_today()):
        run({"kind": job, "text": "", "day": today()}, elder_thread())
        done.add(job)
        ran.append(job)
    return ran


def start(interval: float = 30.0) -> threading.Thread:
    def loop():
        done_by_day: dict[str, set[str]] = {}
        log.info("scheduler on: %s", config())
        while True:
            try:
                tick(datetime.now(), done_by_day)
            except Exception:
                log.exception("scheduler tick failed")
            time.sleep(interval)

    thread = threading.Thread(target=loop, daemon=True, name="sukhamano-scheduler")
    thread.start()
    return thread
