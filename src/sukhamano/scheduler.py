"""The agent's own clock (D-037): morning check-in, a follow-up if there is no reply, evening summary.

Turned on with SCHEDULE_ENABLED=true. Each job runs at most once a day, and only inside a 3-hour
window after its time, so starting the server at noon does not send a "good morning".

"Already ran today" is kept in SQLite (JobLog), so a restart inside a job window does not repeat
the job. A job is recorded only after its run finished: if the process dies between the send and
the record, the job runs again after the restart (at-least-once). For every job a missed message
is worse than a repeated one: no check-in means no follow-up and no alert that day, and a missed
follow-up hides a silent elder; a second "good morning" or summary is only noise.
"""

import logging
import os
import sqlite3
import threading
import time
from datetime import datetime, timedelta

from . import trace

log = logging.getLogger("sukhamano.scheduler")
WINDOW = timedelta(hours=3)
MAX_ATTEMPTS = 3                     # a job that keeps failing is tried at most 3 times a day
RETRY_AFTER = timedelta(minutes=5)   # and not more often than every 5 minutes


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


class JobLog:
    """Which jobs ran on which day, in SQLite so it survives a restart. One run per (day, job),
    whatever thread it went to; the thread is kept for the record."""

    def __init__(self, path: str):
        self._conn = sqlite3.connect(path, check_same_thread=False)
        with self._conn:
            self._conn.execute(
                "CREATE TABLE IF NOT EXISTS scheduler_runs (day TEXT, job TEXT, thread TEXT,"
                " ran_at TEXT, PRIMARY KEY (day, job))")
            self._conn.execute(
                "CREATE TABLE IF NOT EXISTS scheduler_failures (day TEXT, job TEXT, attempts INTEGER,"
                " last_at TEXT, last_error TEXT, PRIMARY KEY (day, job))")

    def failed(self, day: str, job: str) -> tuple[int, datetime | None]:
        row = self._conn.execute("SELECT attempts, last_at FROM scheduler_failures WHERE day = ? AND job = ?",
                                 (day, job)).fetchone()
        return (row[0], datetime.fromisoformat(row[1])) if row else (0, None)

    def record_failure(self, day: str, job: str, at: datetime, error: str) -> int:
        attempts = self.failed(day, job)[0] + 1
        with self._conn:
            self._conn.execute("INSERT OR REPLACE INTO scheduler_failures VALUES (?, ?, ?, ?, ?)",
                               (day, job, attempts, at.isoformat(), error[:200]))
        return attempts

    def done(self, day: str) -> set[str]:
        rows = self._conn.execute("SELECT job FROM scheduler_runs WHERE day = ?", (day,))
        return {job for (job,) in rows}

    def record(self, day: str, job: str, thread: str, ran_at: datetime) -> None:
        with self._conn:
            self._conn.execute("INSERT OR IGNORE INTO scheduler_runs VALUES (?, ?, ?, ?)",
                               (day, job, thread, ran_at.isoformat()))


def tick(now: datetime, jobs: JobLog) -> list[str]:
    """Run whatever is due today and record it after it ran (at-least-once). Returns the jobs that ran."""
    from .runtime import elder_thread, prescription_reminder, replied_today, run, today

    day = now.date().isoformat()
    done = jobs.done(day)
    ran = []
    for job in due_jobs(now, config(), done, replied_today()):
        attempts, last_at = jobs.failed(day, job)
        if attempts >= MAX_ATTEMPTS or (last_at and now - last_at < RETRY_AFTER):
            continue  # gave up for today, or waiting before the next try (D-082)
        thread = elder_thread()
        try:
            run({"kind": job, "text": "", "day": today()}, thread)
        except Exception as e:  # a failing job is retried a few times, spaced out, not every tick
            n = jobs.record_failure(day, job, now, f"{type(e).__name__}: {e}")
            trace.write("scheduler", job, error=type(e).__name__, attempts=n, gave_up=n >= MAX_ATTEMPTS)
            log.warning("job %s failed (attempt %d of %d): %s", job, n, MAX_ATTEMPTS, e)
            continue
        jobs.record(day, job, thread, now)
        ran.append(job)
    # The prescription reminder (D-114): from the morning check-in time on, once per prescription (the
    # store records it), so a server that was down at 8:00 still sends it later the same day.
    if now >= _at(now, config()["check_in"]):
        try:
            if prescription_reminder(now.date()):
                ran.append("rx_reminder")
        except Exception as e:  # never let the reminder stop the check-in jobs; tried again next tick
            log.warning("prescription reminder failed: %s", e)
    return ran


def start(interval: float = 30.0) -> threading.Thread:
    from .runtime import DB_PATH

    def loop():
        jobs = JobLog(DB_PATH)
        log.info("scheduler on: %s", config())
        while True:
            try:
                tick(datetime.now(), jobs)
            except Exception:
                log.exception("scheduler tick failed")
            time.sleep(interval)

    thread = threading.Thread(target=loop, daemon=True, name="sukhamano-scheduler")
    thread.start()
    return thread
