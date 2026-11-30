"""Ingests meeting transcripts from a source into per-meeting trackers.

Retries failed and pending items by id (regardless of ``since``), processes
transcripts oldest first, and records every outcome in an ``IngestLedger``.
A dry run reports what would happen but never writes to the ledger.

Outages vs genuine failures:

* A source item of kind ``unavailable`` (offline, timeout, HTTP 429/5xx) keeps
  its stored status (new ids become ``pending``) and never counts an attempt.
* A model run that ends with ``MODEL_UNAVAILABLE_PREFIX`` counts an outage
  retry instead of an attempt, up to ``max_outage_retries`` per id; after that
  it counts as a normal attempt (a "timeout" that never ends is a real failure).

Ordering: a transcript is held back (recorded ``pending``, not run) while an
older retryable item of the same meeting has not been processed, so a
meeting's tracker always sees its transcripts oldest first, across runs.
"""
from datetime import date, datetime, timedelta
from typing import Callable

from standup_copilot.domain.entities.ingest_report import IngestLine, IngestReport
from standup_copilot.domain.entities.meeting_transcript import (
    FetchProblem,
    FetchResult,
    MeetingTranscript,
)
from standup_copilot.domain.repositories.agent_engine import (
    MODEL_UNAVAILABLE_PREFIX,
    AgentRequest,
)
from standup_copilot.domain.repositories.ingest_ledger import IngestLedger, LedgerEntry
from standup_copilot.domain.repositories.transcript_source import (
    SourceAuthError,
    TranscriptSource,
)
from standup_copilot.domain.rules.accounts import split_source_id
from standup_copilot.domain.usecases.process_transcript import ProcessTranscript

DEFAULT_BACKFILL = timedelta(days=7)
EMAIL_NOT_FOUND = "email not found"
EXCLUDED_BY_FILTER = "excluded by title filter"
SAME_DOC = "same notes doc already processed"
OTHER_ACCOUNT = "already processed via another account"
# problems that may be a second mailbox's unreadable copy of an already-handled meeting
_DEDUPABLE = ("no_access", "no_transcript", "unparseable")

Item = MeetingTranscript | FetchProblem
# source_id -> (meeting_slug, meeting_date, email_time) of a not-yet-processed item
Blockers = dict[str, tuple[str, date | None, datetime | None]]


def _describe(e: Exception) -> str:
    """Never-empty error text (``str(e)`` alone can be ``""``)."""
    return f"{type(e).__name__}: {e}"


class IngestTranscripts:
    def __init__(
        self,
        source: TranscriptSource,
        ledger: IngestLedger,
        make_run: Callable[[str], ProcessTranscript],
        resolve: Callable[[str], str],
        title_filter: Callable[[str], bool],
        clock: Callable[[], datetime],
        max_attempts: int = 3,
        pending_window: timedelta = timedelta(hours=24),
        max_outage_retries: int = 10,
    ) -> None:
        self._source = source
        self._ledger = ledger
        self._make_run = make_run
        self._resolve = resolve
        self._title_filter = title_filter
        self._clock = clock
        self._max_attempts = max_attempts
        self._pending_window = pending_window
        self._max_outage_retries = max_outage_retries

    def execute(
        self, since: date | None, dry_run: bool = False, retry_failed: bool = False
    ) -> IngestReport:
        write = not dry_run
        if retry_failed and write:
            self._ledger.reset_failed()
        report = IngestReport()
        retry = {e.source_id: e for e in self._ledger.retry_candidates(self._max_attempts)}
        capped = self._ledger.capped_ids(self._max_attempts)
        settled = self._ledger.done_ids() | capped
        if since is None:
            since = self._ledger.latest_done_date() or (
                self._clock().date() - DEFAULT_BACKFILL
            )

        retried = self._fetch_retries(retry, report, write)
        new = self._fetch_new(since, settled | set(retry), report)
        transcripts, problems, filtered_ids = self._merge(retried, new, settled)
        self._count_filtered(filtered_ids, retry, report, write)

        transcripts = [t for t in transcripts if self._wanted(t, retry, report, write)]
        problems = [
            p for p in problems
            # an empty title (unparseable subject) might be a standup: keep it
            if not p.meeting_title or self._wanted(p, retry, report, write)
        ]
        blockers: Blockers = {  # retry ids the title filter just settled don't count
            e.source_id: (e.meeting_slug, e.meeting_date, e.email_time)
            for e in retry.values() if self._retryable(e.source_id, write)
        }
        problem_lines = []
        run_accounts = self._run_accounts(transcripts)
        done_meetings = self._ledger.done_meetings()
        for p in problems:
            line = self._other_account_copy(p, run_accounts, done_meetings, write)
            line = line or self._problem(p, write)
            self._track(blockers, p, line, write)
            problem_lines.append(line)
        done_docs = self._ledger.done_doc_ids()
        for t in sorted(transcripts, key=lambda t: (t.meeting_date, t.email_time)):
            line = self._next_transcript(t, blockers, done_docs, write)
            self._track(blockers, t, line, write)
            if line.outcome in ("processed", "would_process") and t.doc_id:
                done_docs.add(t.doc_id)
            report.lines.append(line)
        report.lines.extend(problem_lines)
        report.lines.extend(self._skipped(capped, since))
        return report

    # --- ordering and dedup -----------------------------------------------------

    def _next_transcript(
        self, t: MeetingTranscript, blockers: Blockers, done_docs: set[str], write: bool
    ) -> IngestLine:
        if t.doc_id and t.doc_id in done_docs:
            # e.g. the same notes forwarded again: running it would duplicate inserts
            return self._record(t, "", "done", SAME_DOC, False, write, outcome="skipped")
        try:
            slug = self._resolve(t.meeting_title)
        except Exception as e:  # one bad item must not stop the batch
            return self._record(t, "", "failed", _describe(e), True, write)
        older = self._older_blocker(t, slug, blockers)
        if older is not None:
            detail = f"waiting for {older.isoformat()}"
            # Recorded (no attempt) so it is retried by id next run, whatever ``since`` is.
            return self._record(t, slug, "pending", detail, False, write)
        return self._transcript(t, slug, write)

    @staticmethod
    def _older_blocker(t: MeetingTranscript, slug: str, blockers: Blockers) -> date | None:
        """Meeting date of the oldest unprocessed item of ``slug`` older than ``t``."""
        found: list[date] = []
        for sid, (b_slug, b_date, b_time) in blockers.items():
            if sid == t.source_id or b_slug != slug or b_date is None:
                continue
            if b_date < t.meeting_date or (
                b_date == t.meeting_date and b_time is not None and b_time < t.email_time
            ):
                found.append(b_date)
        return min(found, default=None)

    def _track(self, blockers: Blockers, item: Item, line: IngestLine, write: bool) -> None:
        """Keep ``blockers`` to the items still waiting to be processed."""
        sid = item.source_id
        if line.outcome not in ("failed", "pending") or not self._retryable(sid, write):
            blockers.pop(sid, None)
            return
        slug, mdate, etime = line.meeting_slug, item.meeting_date, item.email_time
        known = blockers.get(sid)
        if known is not None:  # an outage may know less than the ledger did
            slug, mdate, etime = slug or known[0], mdate or known[1], etime or known[2]
        blockers[sid] = (slug, mdate, etime)

    def _retryable(self, source_id: str, write: bool) -> bool:
        if not write:  # dry run: nothing recorded, assume it would be retried
            return True
        entry = self._ledger.get(source_id)
        return entry is not None and (
            entry.status == "pending"
            or (entry.status == "failed" and entry.attempts < self._max_attempts))

    # --- fetching ---------------------------------------------------------------

    def _fetch_retries(
        self, retry: dict[str, LedgerEntry], report: IngestReport, write: bool
    ) -> FetchResult:
        """Fetch retry candidates by id; ids that error or vanish count as failed."""
        if not retry:
            return FetchResult()
        try:
            result = self._source.fetch_ids(set(retry))
        except SourceAuthError:
            raise  # broken auth: the whole run stops, nothing is recorded
        except Exception as e:  # don't let one broken fetch wedge every future run
            error = _describe(e)
            # A whole-call outage says nothing about the items: keep status, no attempt.
            report.lines.extend(
                self._fail_entry(e_, error, write, count_attempt=False, status=e_.status)
                for e_ in retry.values())
            return FetchResult()
        returned = {i.source_id for i in [*result.transcripts, *result.problems]}
        returned.update(result.filtered_ids)
        report.lines.extend(
            self._fail_entry(entry, EMAIL_NOT_FOUND, write)
            for sid, entry in retry.items() if sid not in returned
        )
        return result

    def _fetch_new(self, since: date, exclude: set[str], report: IngestReport) -> FetchResult:
        try:
            return self._source.fetch_new(since, exclude_ids=exclude)
        except SourceAuthError:
            raise
        except Exception as e:  # report, never raise; nothing to record per id
            report.lines.append(IngestLine(
                source_id="", meeting_slug="", meeting_title="", meeting_date=None,
                outcome="failed", writes={}, error=_describe(e), trace_location=None,
            ))
            return FetchResult()

    @staticmethod
    def _merge(
        retried: FetchResult, new: FetchResult, settled: set[str]
    ) -> tuple[list[MeetingTranscript], list[FetchProblem], list[str]]:
        """One item per id (the ``fetch_ids`` copy wins); settled ids are dropped."""
        seen = set(settled)
        transcripts: list[MeetingTranscript] = []
        problems: list[FetchProblem] = []
        filtered: list[str] = []
        for batch in (retried, new):
            for sid in batch.filtered_ids:
                if sid not in seen:
                    seen.add(sid)
                    filtered.append(sid)
        for batch in (retried, new):
            for item in [*batch.transcripts, *batch.problems]:
                if item.source_id in seen:
                    continue
                seen.add(item.source_id)
                if isinstance(item, MeetingTranscript):
                    transcripts.append(item)
                else:
                    problems.append(item)
        return transcripts, problems, filtered

    def _count_filtered(
        self, filtered_ids: list[str], retry: dict[str, LedgerEntry],
        report: IngestReport, write: bool,
    ) -> None:
        """Ids the source's own title filter dropped (never read)."""
        for sid in filtered_ids:
            report.filtered += 1
            entry = retry.get(sid)
            if entry is not None and write:  # a known id that no longer passes: settle it
                self._ledger.record(sid, entry.meeting_slug, entry.meeting_date,
                                    entry.email_time, "done", EXCLUDED_BY_FILTER, False)

    def _wanted(
        self, item: Item, retry: dict[str, LedgerEntry], report: IngestReport, write: bool
    ) -> bool:
        """Title filter. A known (retry) id that no longer passes is settled for good."""
        if self._title_filter(item.meeting_title):
            return True
        report.filtered += 1
        entry = retry.get(item.source_id)
        if entry is not None and write:
            self._ledger.record(item.source_id, entry.meeting_slug, item.meeting_date,
                                item.email_time, "done", EXCLUDED_BY_FILTER, False)
        return False

    # --- per item ---------------------------------------------------------------

    def _transcript(self, t: MeetingTranscript, slug: str, write: bool) -> IngestLine:
        try:
            if not write:
                return self._line(t, slug, "would_process")
            result = self._make_run(slug).execute(
                AgentRequest(transcript=t.transcript, meeting_date=t.meeting_date)
            )
        except Exception as e:  # one bad item must not stop the batch
            return self._record(t, slug, "failed", _describe(e), True, write)
        trace = result.trace_location or None
        if result.error is None:
            return self._record(t, slug, "done", result.trace_location, True, write,
                                writes=result.writes, trace_location=trace)
        if any(result.writes.values()):
            # Partly applied: re-running would duplicate inserts, so never retry it,
            # but still report the failure to the user.
            self._ledger.record(t.source_id, slug, t.meeting_date, t.email_time,
                                "done", f"partial: {result.error}", True, doc_id=t.doc_id)
            return self._line(t, slug, "failed", writes=result.writes,
                              error=result.error, trace_location=trace)
        if result.error.startswith(MODEL_UNAVAILABLE_PREFIX) and self._outage_left(t):
            # transient gateway outage: count an outage retry, not an attempt
            return self._record(t, slug, "failed", result.error, False, write,
                                writes=result.writes, trace_location=trace,
                                count_outage=True)
        return self._record(t, slug, "failed", result.error, True, write,
                            writes=result.writes, trace_location=trace)

    def _outage_left(self, t: MeetingTranscript) -> bool:
        entry = self._ledger.get(t.source_id)
        return (entry.outage_retries if entry else 0) < self._max_outage_retries

    def _problem(self, p: FetchProblem, write: bool) -> IngestLine:
        if p.kind == "unavailable":
            return self._unavailable(p, write)
        try:
            slug = self._resolve(p.meeting_title) if p.meeting_title else ""
        except Exception as e:
            return self._record(p, "", "failed", _describe(e), True, write)
        if p.kind == "no_transcript" and p.email_time is not None and (
            self._clock() - p.email_time < self._pending_window
        ):
            return self._record(p, slug, "pending", p.reason, False, write)
        return self._record(p, slug, "failed", p.reason, True, write)

    def _run_accounts(self, transcripts: list[MeetingTranscript]) -> dict[tuple, set[str]]:
        """``(slug, meeting_date)`` -> account keys of this run's transcripts."""
        found: dict[tuple, set[str]] = {}
        for t in transcripts:
            try:
                slug = self._resolve(t.meeting_title)
            except Exception:
                continue  # that transcript fails on its own later
            found.setdefault((slug, t.meeting_date), set()).add(split_source_id(t.source_id)[0])
        return found

    def _other_account_copy(
        self, p: FetchProblem, run_accounts: dict[tuple, set[str]],
        done_meetings: dict[tuple, set[str]], write: bool,
    ) -> IngestLine | None:
        """A line when ``p`` is an unreadable copy of a meeting another account handled."""
        if p.kind not in _DEDUPABLE or not p.meeting_title or p.meeting_date is None:
            return None
        try:
            slug = self._resolve(p.meeting_title)
        except Exception:
            return None  # fall through to the normal failure handling
        mine = split_source_id(p.source_id)[0]
        key = (slug, p.meeting_date)
        keys = set(run_accounts.get(key, set()))
        keys.update(split_source_id(sid)[0] for sid in done_meetings.get(key, set()))
        if not any(k != mine for k in keys):
            return None
        return self._record(p, slug, "done", OTHER_ACCOUNT, False, write, outcome="skipped")

    def _unavailable(self, p: FetchProblem, write: bool) -> IngestLine:
        """Outage: keep the stored status (new ids are pending), never an attempt.

        The ledger never blanks stored fields, and the report line falls back to
        what the ledger knows, since the problem itself may carry nothing."""
        entry = self._ledger.get(p.source_id)
        try:
            slug = self._resolve(p.meeting_title) if p.meeting_title else ""
        except Exception:
            slug = ""
        status = entry.status if entry is not None and entry.status != "done" else "pending"
        if write:
            self._ledger.record(p.source_id, slug, p.meeting_date, p.email_time,
                                status, p.reason, False)
        line = self._line(p, slug, status, error=p.reason)
        if entry is not None:
            line.meeting_slug = line.meeting_slug or entry.meeting_slug
            line.meeting_date = line.meeting_date or entry.meeting_date
        return line

    def _skipped(self, capped: set[str], since: date) -> list[IngestLine]:
        """Given-up ids are never fetched; report those ``fetch_new`` would have listed.

        ``since`` is an email-received date, so compare the stored email time
        (falling back to the meeting date). Undated entries are reported too.
        """
        lines = []
        for sid in sorted(capped):
            entry = self._ledger.get(sid)
            if entry is None:
                continue
            received = entry.email_time.date() if entry.email_time else entry.meeting_date
            if received is not None and received < since:
                continue
            lines.append(self._entry_line(
                entry, "skipped",
                f"gave up after {entry.attempts} attempts: {entry.detail}",
            ))
        return lines

    # --- recording and report lines -------------------------------------------

    def _fail_entry(
        self, entry: LedgerEntry, error: str, write: bool,
        count_attempt: bool = True, status: str = "failed",
    ) -> IngestLine:
        if write:
            self._ledger.record(entry.source_id, entry.meeting_slug, entry.meeting_date,
                                entry.email_time, status, error, count_attempt)
        return self._entry_line(entry, "failed", error)

    def _record(
        self,
        item: Item,
        slug: str,
        status: str,
        detail: str,
        count_attempt: bool,
        write: bool,
        writes: dict | None = None,
        trace_location: str | None = None,
        count_outage: bool = False,
        outcome: str | None = None,
    ) -> IngestLine:
        if write:
            self._ledger.record(item.source_id, slug, item.meeting_date, item.email_time,
                                status, detail, count_attempt,
                                doc_id=getattr(item, "doc_id", ""),
                                count_outage=count_outage)
        if outcome is None:
            outcome = "processed" if status == "done" else status
        return self._line(item, slug, outcome, writes=writes,
                          error=None if outcome == "processed" else detail,
                          trace_location=trace_location)

    @staticmethod
    def _entry_line(entry: LedgerEntry, outcome: str, error: str) -> IngestLine:
        """A line built from the ledger alone (it keeps no meeting title)."""
        return IngestLine(
            source_id=entry.source_id,
            meeting_slug=entry.meeting_slug,
            meeting_title="",
            meeting_date=entry.meeting_date,
            outcome=outcome,
            writes={},
            error=error,
            trace_location=None,
        )

    @staticmethod
    def _line(
        item: Item,
        slug: str,
        outcome: str,
        writes: dict | None = None,
        error: str | None = None,
        trace_location: str | None = None,
    ) -> IngestLine:
        return IngestLine(
            source_id=item.source_id,
            meeting_slug=slug,
            meeting_title=item.meeting_title,
            meeting_date=item.meeting_date,
            outcome=outcome,
            writes=writes or {},
            error=error,
            trace_location=trace_location,
        )
