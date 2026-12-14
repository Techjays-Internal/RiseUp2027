"""IngestTranscripts: ordering, retries, pending transcripts, per-meeting routing."""
from datetime import date, datetime, timedelta, timezone

from standup_copilot.data.repositories.in_memory_ingest_ledger import InMemoryIngestLedger
from standup_copilot.domain.entities.meeting_transcript import (
    FetchProblem,
    FetchResult,
    MeetingTranscript,
)
from standup_copilot.domain.repositories.agent_engine import AgentRequest
from standup_copilot.domain.repositories.transcript_source import TranscriptSource
from standup_copilot.domain.rules.meetings import meeting_slug
from standup_copilot.domain.usecases.ingest_transcripts import IngestTranscripts
from standup_copilot.domain.usecases.process_transcript import RunResult

NOW = datetime(2026, 1, 10, 12, 0, tzinfo=timezone.utc)


def _t(source_id, day, hour=9, title="Larkspur Standup", text=None):
    return MeetingTranscript(
        source_id=source_id, meeting_title=title, meeting_date=date(2026, 1, day),
        email_time=datetime(2026, 1, day, hour, 0, tzinfo=timezone.utc),
        transcript=text or f"Ana: transcript {source_id}",
        doc_url="https://example.invalid/doc",
    )


def _p(source_id, kind="no_transcript", title="Larkspur Standup",
       email_time=NOW - timedelta(hours=1), day=10):
    return FetchProblem(
        source_id=source_id, meeting_title=title,
        meeting_date=date(2026, 1, day) if day else None,
        email_time=email_time, kind=kind, reason=f"{kind} reason",
    )


class FakeSource(TranscriptSource):
    """A mailbox of id -> transcript-or-problem; tests mutate it between runs.

    Like Gmail's ``after:``, ``fetch_new`` filters on the email *received* date;
    items with no known email time are always listed.
    """

    def __init__(self, *items):
        self.mailbox = {i.source_id: i for i in items}
        self.new_calls: list[tuple[date, set[str]]] = []
        self.id_calls: list[set[str]] = []

    def _result(self, ids) -> FetchResult:
        items = [self.mailbox[i] for i in ids]
        transcripts = [i for i in items if isinstance(i, MeetingTranscript)]
        problems = [i for i in items if isinstance(i, FetchProblem)]
        # deliberately NOT sorted: the use case must order them itself
        return FetchResult(transcripts=transcripts, problems=problems)

    def fetch_new(self, since, exclude_ids):
        self.new_calls.append((since, set(exclude_ids)))
        return self._result([
            sid for sid, item in self.mailbox.items()
            if sid not in exclude_ids
            and (item.email_time is None or item.email_time.date() >= since)
        ])

    def fetch_ids(self, ids):
        self.id_calls.append(set(ids))
        return self._result([sid for sid in self.mailbox if sid in ids])


class StubRun:
    def __init__(self, factory, slug):
        self._factory, self._slug = factory, slug

    def execute(self, request: AgentRequest) -> RunResult:
        self._factory.calls.append((self._slug, request))
        outcome = self._factory.outcomes.get(request.transcript)
        if isinstance(outcome, Exception):
            raise outcome
        if isinstance(outcome, str):
            return RunResult(extraction=None, error=outcome, trace_location="t.jsonl")
        if isinstance(outcome, tuple):
            error, inserted = outcome
            return RunResult(extraction=None, error=error, trace_location="t.jsonl",
                             writes={"updated": [], "resolved": [], **inserted})
        return RunResult(extraction=None, writes={"inserted": [1], "updated": [],
                                                  "resolved": []},
                         trace_location="t.jsonl")


class FakeRuns:
    """make_run factory. ``outcomes`` maps transcript text -> error str, exception,
    or (error, writes) tuple."""

    def __init__(self):
        self.outcomes: dict = {}
        self.calls: list[tuple[str, AgentRequest]] = []
        self.slugs: list[str] = []

    def __call__(self, slug):
        self.slugs.append(slug)
        return StubRun(self, slug)

    @property
    def transcripts(self):
        return [r.transcript for _, r in self.calls]


class Clock:
    def __init__(self, now=NOW):
        self.now = now

    def __call__(self):
        return self.now


def _standups_only(title):
    return "standup" in title.lower()


def _build(source, ledger=None, runs=None, clock=None, resolve=meeting_slug,
           title_filter=_standups_only, **kw):
    ledger = ledger or InMemoryIngestLedger()
    runs = runs or FakeRuns()
    clock = clock or Clock()
    uc = IngestTranscripts(
        source=source, ledger=ledger, make_run=runs, resolve=resolve,
        title_filter=title_filter, clock=clock, **kw,
    )
    return uc, ledger, runs, clock


def _outcomes(report):
    return {line.source_id: line.outcome for line in report.lines}


def test_processes_oldest_first():
    source = FakeSource(_t("c", 8), _t("b", 6, hour=11), _t("a", 6, hour=8))
    uc, ledger, runs, _ = _build(source)
    report = uc.execute(since=date(2026, 1, 1))
    assert runs.transcripts == ["Ana: transcript a", "Ana: transcript b",
                                "Ana: transcript c"]
    assert [line.source_id for line in report.lines] == ["a", "b", "c"]
    assert report.processed == 3
    assert ledger.done_ids() == {"a", "b", "c"}
    assert runs.calls[0][1].meeting_date == date(2026, 1, 6)
    line = report.lines[0]
    assert (line.meeting_slug, line.meeting_title) == ("larkspur-standup",
                                                       "Larkspur Standup")
    assert line.writes == {"inserted": [1], "updated": [], "resolved": []}
    assert line.trace_location == "t.jsonl" and line.error is None


def test_failed_earlier_email_retried_after_later_success():
    # different meetings: a failure in one never holds back another
    source = FakeSource(_t("early", 5), _t("late", 7, title="Wren Standup"))
    uc, ledger, runs, _ = _build(source)
    runs.outcomes["Ana: transcript early"] = "model timeout"
    first = uc.execute(since=None)
    assert _outcomes(first) == {"early": "failed", "late": "processed"}
    assert ledger.latest_done_date() == date(2026, 1, 7)

    runs.outcomes.clear()
    second = uc.execute(since=None)
    # retried by id even though it is older than the default since (latest done date)
    assert source.id_calls[-1] == {"early"}
    assert source.new_calls[-1] == (date(2026, 1, 7), {"early", "late"})
    assert _outcomes(second) == {"early": "processed"}
    assert ledger.get("early").status == "done"


def test_missing_transcript_pending_then_processed():
    source = FakeSource(_p("m1"))
    uc, ledger, runs, _ = _build(source)
    first = uc.execute(since=date(2026, 1, 1))
    assert _outcomes(first) == {"m1": "pending"}
    entry = ledger.get("m1")
    assert (entry.status, entry.attempts) == ("pending", 0)
    assert first.lines[0].error == "no_transcript reason"

    source.mailbox["m1"] = _t("m1", 10)
    second = uc.execute(since=date(2026, 1, 1))
    assert source.id_calls[-1] == {"m1"}
    assert _outcomes(second) == {"m1": "processed"}
    assert ledger.get("m1").status == "done"


def test_missing_transcript_after_window_counts_as_failed():
    source = FakeSource(
        _p("old", email_time=NOW - timedelta(hours=25)),
        _p("undated", email_time=None, day=None),
        _p("noaccess", kind="no_access"),
    )
    uc, ledger, _, _ = _build(source)
    report = uc.execute(since=date(2026, 1, 1))
    assert _outcomes(report) == {"old": "failed", "undated": "failed",
                                 "noaccess": "failed"}
    assert ledger.get("old").attempts == 1
    assert ledger.get("noaccess").detail == "no_access reason"


def test_pending_ages_into_failed_on_a_later_run():
    source = FakeSource(_p("m1"))
    uc, ledger, _, clock = _build(source)
    uc.execute(since=date(2026, 1, 1))
    clock.now = NOW + timedelta(hours=24)
    report = uc.execute(since=date(2026, 1, 1))
    assert _outcomes(report) == {"m1": "failed"}
    assert (ledger.get("m1").status, ledger.get("m1").attempts) == ("failed", 1)


def test_three_failures_then_skipped():
    source = FakeSource(_t("m1", 8))
    uc, ledger, runs, _ = _build(source)
    runs.outcomes["Ana: transcript m1"] = "bad output"
    for _ in range(3):
        assert _outcomes(uc.execute(since=date(2026, 1, 1))) == {"m1": "failed"}
    assert ledger.get("m1").attempts == 3

    calls_before = len(runs.calls)
    id_calls_before = len(source.id_calls)
    report = uc.execute(since=date(2026, 1, 1))
    assert _outcomes(report) == {"m1": "skipped"}
    assert report.skipped == 1
    assert report.lines[0].meeting_slug == "larkspur-standup"
    assert report.lines[0].meeting_date == date(2026, 1, 8)
    assert len(runs.calls) == calls_before
    assert len(source.id_calls) == id_calls_before  # no retry candidates -> no fetch_ids
    assert "m1" in source.new_calls[-1][1]  # capped id excluded: never fetched
    assert ledger.get("m1").attempts == 3


def test_capped_id_never_passed_to_source_and_skipped_only_within_since():
    ledger = InMemoryIngestLedger()
    for _ in range(3):
        ledger.record("old", "larkspur-standup", date(2026, 1, 2),
                      datetime(2026, 1, 2, 9, tzinfo=timezone.utc), "failed", "bad", True)
        ledger.record("recent", "larkspur-standup", date(2026, 1, 8),
                      datetime(2026, 1, 8, 9, tzinfo=timezone.utc), "failed", "bad", True)
    source = FakeSource(_t("old", 2), _t("recent", 8))
    uc, _, runs, _ = _build(source, ledger=ledger)
    report = uc.execute(since=date(2026, 1, 5))
    assert _outcomes(report) == {"recent": "skipped"}
    assert source.id_calls == []
    assert {"old", "recent"} <= source.new_calls[-1][1]
    assert runs.calls == []


def test_partial_writes_then_error_recorded_done_and_reported_failed():
    source = FakeSource(_t("a", 8))
    uc, ledger, runs, _ = _build(source)
    runs.outcomes["Ana: transcript a"] = ("tracker write failed", {"inserted": [4]})
    report = uc.execute(since=date(2026, 1, 1))
    assert _outcomes(report) == {"a": "failed"}
    assert report.lines[0].error == "tracker write failed"
    assert report.lines[0].writes["inserted"] == [4]
    entry = ledger.get("a")
    assert (entry.status, entry.attempts, entry.detail) == (
        "done", 1, "partial: tracker write failed")
    runs.outcomes.clear()
    uc.execute(since=date(2026, 1, 1))
    assert len(runs.calls) == 1  # never re-run, so no duplicate inserts


def test_error_without_writes_stays_failed_and_retried():
    source = FakeSource(_t("a", 8))
    uc, ledger, runs, _ = _build(source)
    runs.outcomes["Ana: transcript a"] = ("model timeout", {"inserted": []})
    uc.execute(since=date(2026, 1, 1))
    assert ledger.get("a").status == "failed"
    runs.outcomes.clear()
    assert _outcomes(uc.execute(since=date(2026, 1, 1))) == {"a": "processed"}


def test_retry_candidate_missing_from_source_ages_out():
    source = FakeSource(_p("gone"))
    uc, ledger, runs, _ = _build(source)
    uc.execute(since=date(2026, 1, 1))
    assert ledger.get("gone").status == "pending"
    del source.mailbox["gone"]
    for attempt in (1, 2, 3):
        report = uc.execute(since=date(2026, 1, 1))
        assert _outcomes(report) == {"gone": "failed"}
        assert report.lines[0].error == "email not found"
        entry = ledger.get("gone")
        assert (entry.status, entry.attempts, entry.detail) == (
            "failed", attempt, "email not found")
        assert entry.meeting_slug == "larkspur-standup"
    id_calls_before = len(source.id_calls)
    assert _outcomes(uc.execute(since=date(2026, 1, 1))) == {"gone": "skipped"}
    assert len(source.id_calls) == id_calls_before


def test_retry_failed_resets():
    source = FakeSource(_t("m1", 8))
    uc, ledger, runs, _ = _build(source)
    runs.outcomes["Ana: transcript m1"] = "bad output"
    for _ in range(3):
        uc.execute(since=date(2026, 1, 1))
    runs.outcomes.clear()
    report = uc.execute(since=date(2026, 1, 1), retry_failed=True)
    assert source.id_calls[-1] == {"m1"}
    assert _outcomes(report) == {"m1": "processed"}
    assert ledger.get("m1").status == "done"


def test_filtered_not_recorded_only_counted():
    source = FakeSource(
        _t("social", 8, title="Friday Social"),
        _p("social-missing", title="Friday Social"),
        _p("garbled", kind="unparseable", title="", email_time=None, day=None),
        _t("standup", 8),
    )
    uc, ledger, runs, _ = _build(source)
    report = uc.execute(since=date(2026, 1, 1))
    assert report.filtered == 2
    assert ledger.get("social") is None and ledger.get("social-missing") is None
    assert _outcomes(report) == {"standup": "processed", "garbled": "failed"}
    garbled = next(line for line in report.lines if line.source_id == "garbled")
    assert (garbled.meeting_slug, garbled.meeting_title) == ("", "")
    assert ledger.get("garbled").meeting_slug == ""
    assert runs.slugs == ["larkspur-standup"]


def test_dry_run_records_nothing():
    source = FakeSource(_t("a", 8), _t("b", 9), _p("c"))
    uc, ledger, runs, _ = _build(source)
    report = uc.execute(since=date(2026, 1, 1), dry_run=True)
    assert [(line.source_id, line.outcome) for line in report.lines] == [
        ("a", "would_process"), ("b", "would_process"), ("c", "pending")]
    assert runs.calls == [] and runs.slugs == []
    assert ledger.get("a") is None and ledger.get("c") is None


def test_each_meeting_routed_to_own_tracker():
    source = FakeSource(
        _t("a", 8, hour=9, title="Larkspur Standup"),
        _t("b", 8, hour=10, title="Wren Team Standup"),
    )
    uc, ledger, runs, _ = _build(source)
    report = uc.execute(since=date(2026, 1, 1))
    assert [slug for slug, _ in runs.calls] == ["larkspur-standup", "wren-team-standup"]
    assert [line.meeting_slug for line in report.lines] == [
        "larkspur-standup", "wren-team-standup"]
    assert ledger.get("b").meeting_slug == "wren-team-standup"


def test_exception_in_one_item_does_not_stop_others():
    source = FakeSource(_t("a", 8), _t("b", 9, title="Wren Standup"))
    uc, ledger, runs, _ = _build(source)
    runs.outcomes["Ana: transcript a"] = RuntimeError("boom")
    report = uc.execute(since=date(2026, 1, 1))
    assert _outcomes(report) == {"a": "failed", "b": "processed"}
    assert report.lines[0].error == "RuntimeError: boom"
    entry = ledger.get("a")
    assert (entry.status, entry.attempts, entry.detail) == ("failed", 1, "RuntimeError: boom")


def test_run_error_recorded_as_failed_with_error():
    source = FakeSource(_t("a", 8))
    uc, ledger, runs, _ = _build(source)
    runs.outcomes["Ana: transcript a"] = "engine said no"
    report = uc.execute(since=date(2026, 1, 1))
    assert report.lines[0].error == "engine said no"
    assert ledger.get("a").detail == "engine said no"


def test_default_since_seven_days_on_empty_ledger():
    source = FakeSource()
    uc, _, _, _ = _build(source)
    uc.execute(since=None)
    assert source.new_calls == [(date(2026, 1, 3), set())]
    assert source.id_calls == []  # empty retry list -> no fetch_ids call
    uc.execute(since=date(2025, 12, 1))
    assert source.new_calls[-1][0] == date(2025, 12, 1)


# --- fix round 1 -------------------------------------------------------------

def _fail_three_times(uc, runs, text):
    runs.outcomes[text] = "bad output"
    for _ in range(3):
        uc.execute(since=date(2026, 1, 1))
    runs.outcomes.clear()


def test_dry_run_with_retry_failed_leaves_attempts_unchanged():
    source = FakeSource(_t("m1", 8))
    uc, ledger, runs, _ = _build(source)
    _fail_three_times(uc, runs, "Ana: transcript m1")
    report = uc.execute(since=date(2026, 1, 1), dry_run=True, retry_failed=True)
    assert ledger.get("m1").attempts == 3
    assert ledger.capped_ids(3) == {"m1"}
    assert _outcomes(report) == {"m1": "skipped"}
    assert len(runs.calls) == 3


def test_filtered_retry_candidate_recorded_done_and_never_fetched_again():
    allowed = ["standup"]
    source = FakeSource(_p("m1"))
    uc, ledger, _, _ = _build(
        source, title_filter=lambda t: any(a in t.lower() for a in allowed))
    uc.execute(since=date(2026, 1, 1))
    assert ledger.get("m1").status == "pending"

    allowed[:] = ["planning"]  # user narrows INGEST_TITLE_FILTER
    report = uc.execute(since=date(2026, 1, 1))
    assert source.id_calls[-1] == {"m1"}
    assert report.filtered == 1 and report.lines == []
    entry = ledger.get("m1")
    assert (entry.status, entry.attempts, entry.detail) == (
        "done", 0, "excluded by title filter")

    id_calls = len(source.id_calls)
    report = uc.execute(since=date(2026, 1, 1))
    assert len(source.id_calls) == id_calls
    assert "m1" in source.new_calls[-1][1]
    assert report.filtered == 0


def test_brand_new_filtered_email_still_unrecorded():
    source = FakeSource(_t("social", 8, title="Friday Social"))
    uc, ledger, _, _ = _build(source)
    assert uc.execute(since=date(2026, 1, 1)).filtered == 1
    assert ledger.get("social") is None


class SloppySource(FakeSource):
    """Ignores exclude_ids and lists every item twice."""

    def fetch_new(self, since, exclude_ids):
        self.new_calls.append((since, set(exclude_ids)))
        once = self._result(list(self.mailbox))
        return FetchResult(transcripts=once.transcripts * 2, problems=once.problems * 2)

    def fetch_ids(self, ids):
        self.id_calls.append(set(ids))
        once = self._result(list(self.mailbox))
        return FetchResult(transcripts=once.transcripts * 2, problems=once.problems * 2)


def test_each_id_runs_once_even_if_source_repeats_and_ignores_excludes():
    ledger = InMemoryIngestLedger()
    t8 = datetime(2026, 1, 8, 9, tzinfo=timezone.utc)
    ledger.record("done", "larkspur-standup", date(2026, 1, 8), t8, "done", "", True)
    for _ in range(3):
        ledger.record("capped", "larkspur-standup", date(2026, 1, 8), t8,
                      "failed", "bad", True)
    ledger.record("retry", "larkspur-standup", date(2026, 1, 8), t8,
                  "pending", "r", False)
    source = SloppySource(_t("done", 8), _t("capped", 8), _t("retry", 8, hour=10),
                          _t("new", 9))
    uc, _, runs, _ = _build(source, ledger=ledger)
    report = uc.execute(since=date(2026, 1, 1))
    assert sorted(runs.transcripts) == ["Ana: transcript new", "Ana: transcript retry"]
    assert sorted((l.source_id, l.outcome) for l in report.lines) == [
        ("capped", "skipped"), ("new", "processed"), ("retry", "processed")]


def test_duplicate_prefers_fetch_ids_copy():
    ledger = InMemoryIngestLedger()
    ledger.record("r", "larkspur-standup", date(2026, 1, 8), None, "pending", "", False)

    class Split(FakeSource):
        def fetch_ids(self, ids):
            self.id_calls.append(set(ids))
            return FetchResult(transcripts=[_t("r", 8, text="from fetch_ids")])

        def fetch_new(self, since, exclude_ids):
            self.new_calls.append((since, set(exclude_ids)))
            return FetchResult(problems=[_p("r")])

    uc, _, runs, _ = _build(Split(), ledger=ledger)
    report = uc.execute(since=date(2026, 1, 1))
    assert runs.transcripts == ["from fetch_ids"]
    assert _outcomes(report) == {"r": "processed"}


class BrokenIdsSource(FakeSource):
    def fetch_ids(self, ids):
        self.id_calls.append(set(ids))
        raise RuntimeError("quota exceeded")


def test_fetch_ids_exception_fails_retry_ids_and_continues():
    ledger = InMemoryIngestLedger()
    ledger.record("r", "larkspur-standup", date(2026, 1, 8), None, "pending", "", False)
    source = BrokenIdsSource(_t("r", 8), _t("new", 9, title="Wren Standup"))
    uc, _, runs, _ = _build(source, ledger=ledger)
    report = uc.execute(since=date(2026, 1, 1))
    assert _outcomes(report) == {"r": "failed", "new": "processed"}
    r_line = next(l for l in report.lines if l.source_id == "r")
    assert r_line.error == "RuntimeError: quota exceeded"
    entry = ledger.get("r")
    assert (entry.status, entry.attempts, entry.detail) == (
        "pending", 0, "RuntimeError: quota exceeded")  # outage: status kept, no attempt
    assert runs.transcripts == ["Ana: transcript new"]  # r not run via fetch_new


def test_fetch_ids_exception_keeps_failed_status_without_counting_attempt():
    ledger = InMemoryIngestLedger()
    ledger.record("r", "larkspur-standup", date(2026, 1, 8), None, "failed", "x", True)
    uc, _, _, _ = _build(BrokenIdsSource(_t("r", 8)), ledger=ledger)
    uc.execute(since=date(2026, 1, 1))
    entry = ledger.get("r")
    assert (entry.status, entry.attempts) == ("failed", 1)


def test_model_unavailable_is_failed_without_counting_attempt():
    ledger = InMemoryIngestLedger()
    uc, _, runs, _ = _build(FakeSource(_t("m1", 8)), ledger=ledger)
    runs.outcomes["Ana: transcript m1"] = "model unavailable: connection refused"
    for _ in range(5):  # never reaches the 3-attempt cap
        report = uc.execute(since=date(2026, 1, 1))
        assert _outcomes(report) == {"m1": "failed"}
    entry = ledger.get("m1")
    assert (entry.status, entry.attempts) == ("failed", 0)
    runs.outcomes.clear()
    assert _outcomes(uc.execute(since=date(2026, 1, 1))) == {"m1": "processed"}


def test_model_unavailable_with_writes_is_still_done_partial():
    ledger = InMemoryIngestLedger()
    uc, _, runs, _ = _build(FakeSource(_t("m1", 8)), ledger=ledger)
    runs.outcomes["Ana: transcript m1"] = ("model unavailable: x", {"inserted": [1]})
    report = uc.execute(since=date(2026, 1, 1))
    assert _outcomes(report) == {"m1": "failed"}
    entry = ledger.get("m1")
    assert entry.status == "done" and entry.detail.startswith("partial: model unavailable")


def test_other_run_errors_still_count_attempts():
    ledger = InMemoryIngestLedger()
    uc, _, runs, _ = _build(FakeSource(_t("m1", 8)), ledger=ledger)
    runs.outcomes["Ana: transcript m1"] = "validation failed"
    uc.execute(since=date(2026, 1, 1))
    assert ledger.get("m1").attempts == 1


class BrokenNewSource(FakeSource):
    def fetch_new(self, since, exclude_ids):
        self.new_calls.append((since, set(exclude_ids)))
        raise OSError("network down")


def test_fetch_new_exception_reported_without_raising():
    source = BrokenNewSource(_t("a", 8))
    uc, ledger, runs, _ = _build(source)
    report = uc.execute(since=date(2026, 1, 1))
    assert len(report.lines) == 1
    line = report.lines[0]
    assert (line.source_id, line.outcome, line.error) == (
        "", "failed", "OSError: network down")
    assert report.failed == 1
    assert ledger.get("a") is None and runs.calls == []


def test_fetch_new_exception_still_processes_fetched_retries():
    ledger = InMemoryIngestLedger()
    ledger.record("r", "larkspur-standup", date(2026, 1, 8), None, "pending", "", False)
    source = BrokenNewSource(_t("r", 8))
    uc, _, _, _ = _build(source, ledger=ledger)
    report = uc.execute(since=date(2026, 1, 1))
    assert sorted((l.source_id, l.outcome) for l in report.lines) == [
        ("", "failed"), ("r", "processed")]
    assert ledger.get("r").status == "done"


def _picky_resolve(title):
    if title.startswith("Bad"):
        raise ValueError("cannot resolve")
    return meeting_slug(title)


def test_problem_resolve_error_does_not_abort_others():
    source = FakeSource(_p("bad", title="Bad Standup"), _p("ok"))
    uc, ledger, _, _ = _build(source, resolve=_picky_resolve)
    report = uc.execute(since=date(2026, 1, 1))
    assert _outcomes(report) == {"bad": "failed", "ok": "pending"}
    bad = next(l for l in report.lines if l.source_id == "bad")
    assert bad.error == "ValueError: cannot resolve"
    assert ledger.get("bad").detail == "ValueError: cannot resolve"
    assert ledger.get("ok").status == "pending"


def test_dry_run_resolve_error_records_nothing():
    source = FakeSource(_t("bad", 8, title="Bad Standup"))
    uc, ledger, _, _ = _build(source, resolve=_picky_resolve)
    report = uc.execute(since=date(2026, 1, 1), dry_run=True)
    assert _outcomes(report) == {"bad": "failed"}
    assert ledger.get("bad") is None


def test_dry_run_shows_problems_and_missing_ids_without_recording():
    ledger = InMemoryIngestLedger()
    ledger.record("gone", "larkspur-standup", date(2026, 1, 8), None,
                  "pending", "r", False)
    source = FakeSource(
        _p("fresh"),
        _p("stale", email_time=NOW - timedelta(hours=30), day=9),
    )
    uc, _, _, _ = _build(source, ledger=ledger)
    report = uc.execute(since=date(2026, 1, 1), dry_run=True)
    assert _outcomes(report) == {"gone": "failed", "fresh": "pending", "stale": "failed"}
    gone = next(l for l in report.lines if l.source_id == "gone")
    assert gone.error == "email not found"
    entry = ledger.get("gone")
    assert (entry.status, entry.attempts) == ("pending", 0)
    assert ledger.get("fresh") is None and ledger.get("stale") is None


# --- final fix wave ----------------------------------------------------------

import pytest  # noqa: E402

from standup_copilot.domain.repositories.agent_engine import (  # noqa: E402
    MODEL_ERROR_PREFIX,
    MODEL_UNAVAILABLE_PREFIX,
)
from standup_copilot.domain.repositories.transcript_source import (  # noqa: E402
    SourceAuthError,
)


def _offline(source_id):
    """What the Gmail source returns for a message it could not reach."""
    return FetchProblem(source_id=source_id, meeting_title="", meeting_date=None,
                        email_time=None, kind="unavailable", reason="OSError: offline")


class OfflineSource(FakeSource):
    """Offline: listing raises, and every per-id get comes back unavailable."""

    def fetch_new(self, since, exclude_ids):
        self.new_calls.append((since, set(exclude_ids)))
        raise OSError("offline")

    def fetch_ids(self, ids):
        self.id_calls.append(set(ids))
        return FetchResult(problems=[_offline(i) for i in sorted(ids)])


def test_offline_keeps_pending_at_zero_attempts_with_fields_intact():
    source = FakeSource(_p("m1"))
    uc, ledger, _, _ = _build(source)
    uc.execute(since=date(2026, 1, 1))
    before = ledger.get("m1")
    assert (before.status, before.attempts) == ("pending", 0)

    offline = OfflineSource()
    uc2, _, _, _ = _build(offline, ledger=ledger)
    for _ in range(3):
        report = uc2.execute(since=date(2026, 1, 1))
        assert _outcomes(report)["m1"] == "pending"
    entry = ledger.get("m1")
    assert (entry.status, entry.attempts) == ("pending", 0)
    assert entry.meeting_slug == before.meeting_slug == "larkspur-standup"
    assert entry.meeting_date == before.meeting_date
    assert entry.email_time == before.email_time
    line = next(l for l in report.lines if l.source_id == "m1")
    assert line.meeting_slug == "larkspur-standup"  # shown from the ledger


def test_offline_fetch_ids_raising_oserror_keeps_pending():
    ledger = InMemoryIngestLedger()
    ledger.record("m1", "larkspur-standup", date(2026, 1, 8),
                  datetime(2026, 1, 8, 9, tzinfo=timezone.utc), "pending", "r", False)

    class Raising(FakeSource):
        def fetch_ids(self, ids):
            raise OSError("offline")

        def fetch_new(self, since, exclude_ids):
            raise OSError("offline")

    uc, _, _, _ = _build(Raising(), ledger=ledger)
    for _ in range(3):
        uc.execute(since=date(2026, 1, 1))
    entry = ledger.get("m1")
    assert (entry.status, entry.attempts, entry.meeting_slug) == (
        "pending", 0, "larkspur-standup")
    assert entry.meeting_date == date(2026, 1, 8) and entry.email_time is not None


def test_unavailable_new_id_recorded_pending_without_attempt():
    source = FakeSource(_p("m1", kind="unavailable"))
    uc, ledger, _, _ = _build(source)
    report = uc.execute(since=date(2026, 1, 1))
    assert _outcomes(report) == {"m1": "pending"}
    assert (ledger.get("m1").status, ledger.get("m1").attempts) == ("pending", 0)


def test_unavailable_keeps_failed_status_without_attempt():
    ledger = InMemoryIngestLedger()
    ledger.record("m1", "larkspur-standup", date(2026, 1, 8), None, "failed", "x", True)
    source = FakeSource(_offline("m1"))
    uc, _, _, _ = _build(source, ledger=ledger)
    report = uc.execute(since=date(2026, 1, 1))
    assert _outcomes(report) == {"m1": "failed"}
    entry = ledger.get("m1")
    assert (entry.status, entry.attempts, entry.meeting_slug) == (
        "failed", 1, "larkspur-standup")


def test_unavailable_never_ages_into_failed():
    source = FakeSource(_p("m1", kind="unavailable", email_time=NOW - timedelta(hours=48)))
    uc, ledger, _, _ = _build(source)
    uc.execute(since=date(2026, 1, 1))
    assert (ledger.get("m1").status, ledger.get("m1").attempts) == ("pending", 0)


class AuthFailingSource(FakeSource):
    def __init__(self, *items, where):
        super().__init__(*items)
        self.where = where

    def fetch_ids(self, ids):
        if self.where == "ids":
            raise SourceAuthError("token revoked")
        return super().fetch_ids(ids)

    def fetch_new(self, since, exclude_ids):
        if self.where == "new":
            raise SourceAuthError("token revoked")
        return super().fetch_new(since, exclude_ids)


@pytest.mark.parametrize("where", ["ids", "new"])
def test_source_auth_error_propagates(where):
    ledger = InMemoryIngestLedger()
    ledger.record("m1", "larkspur-standup", date(2026, 1, 8), None, "pending", "r", False)
    uc, _, _, _ = _build(AuthFailingSource(_t("m1", 8), where=where), ledger=ledger)
    with pytest.raises(SourceAuthError):
        uc.execute(since=date(2026, 1, 1))
    assert (ledger.get("m1").status, ledger.get("m1").attempts) == ("pending", 0)


def test_model_constants_shared():
    assert MODEL_UNAVAILABLE_PREFIX == "model unavailable"
    assert MODEL_ERROR_PREFIX == "model error"


def test_model_outage_retries_capped_then_counted():
    ledger = InMemoryIngestLedger()
    uc, _, runs, _ = _build(FakeSource(_t("m1", 8)), ledger=ledger, max_outage_retries=10)
    runs.outcomes["Ana: transcript m1"] = f"{MODEL_UNAVAILABLE_PREFIX}: APITimeoutError"
    for n in range(1, 11):
        uc.execute(since=date(2026, 1, 1))
        entry = ledger.get("m1")
        assert (entry.attempts, entry.outage_retries) == (0, n)
    uc.execute(since=date(2026, 1, 1))
    entry = ledger.get("m1")
    assert (entry.status, entry.attempts, entry.outage_retries) == ("failed", 1, 10)


def test_model_error_counts_an_attempt():
    ledger = InMemoryIngestLedger()
    uc, _, runs, _ = _build(FakeSource(_t("m1", 8)), ledger=ledger)
    runs.outcomes["Ana: transcript m1"] = f"{MODEL_ERROR_PREFIX}: BadRequestError: 400"
    uc.execute(since=date(2026, 1, 1))
    assert (ledger.get("m1").attempts, ledger.get("m1").outage_retries) == (1, 0)


# ordering across runs (fix 4)

def test_newer_transcript_held_behind_older_pending_then_both_in_order():
    source = FakeSource(_p("day1", day=8, email_time=NOW - timedelta(hours=1)))
    uc, ledger, runs, _ = _build(source)
    uc.execute(since=date(2026, 1, 1))
    assert ledger.get("day1").status == "pending"

    source.mailbox["day2"] = _t("day2", 9)
    report = uc.execute(since=date(2026, 1, 1))
    assert _outcomes(report) == {"day1": "pending", "day2": "pending"}
    held = next(l for l in report.lines if l.source_id == "day2")
    assert held.error == "waiting for 2026-01-08"
    assert runs.calls == []
    entry = ledger.get("day2")
    assert (entry.status, entry.attempts) == ("pending", 0)  # kept for the next run

    source.mailbox["day1"] = _t("day1", 8)
    report = uc.execute(since=date(2026, 1, 1))
    assert _outcomes(report) == {"day1": "processed", "day2": "processed"}
    assert runs.transcripts == ["Ana: transcript day1", "Ana: transcript day2"]


def test_newer_held_behind_older_failure_in_same_run():
    source = FakeSource(_t("d1", 8), _t("d2", 9))
    uc, ledger, runs, _ = _build(source)
    runs.outcomes["Ana: transcript d1"] = "bad output"
    report = uc.execute(since=date(2026, 1, 1))
    assert _outcomes(report) == {"d1": "failed", "d2": "pending"}
    assert runs.transcripts == ["Ana: transcript d1"]
    runs.outcomes.clear()
    report = uc.execute(since=date(2026, 1, 1))
    assert _outcomes(report) == {"d1": "processed", "d2": "processed"}
    assert runs.transcripts[-2:] == ["Ana: transcript d1", "Ana: transcript d2"]


def test_hold_only_applies_to_same_meeting_and_older_entries():
    ledger = InMemoryIngestLedger()
    ledger.record("old-other", "wren-standup", date(2026, 1, 7), None, "pending", "", False)
    ledger.record("newer-same", "larkspur-standup", date(2026, 1, 9), None,
                  "pending", "", False)
    source = FakeSource(_p("old-other", title="Wren Standup", day=7),
                        _p("newer-same", day=9), _t("t", 8))
    uc, _, runs, _ = _build(source, ledger=ledger)
    report = uc.execute(since=date(2026, 1, 1))
    assert _outcomes(report)["t"] == "processed"


def test_capped_older_entry_does_not_hold():
    ledger = InMemoryIngestLedger()
    for _ in range(3):
        ledger.record("dead", "larkspur-standup", date(2026, 1, 7), None, "failed", "x", True)
    uc, _, _, _ = _build(FakeSource(_t("t", 8)), ledger=ledger)
    assert _outcomes(uc.execute(since=date(2026, 1, 1)))["t"] == "processed"


def test_dry_run_reports_hold_without_recording():
    ledger = InMemoryIngestLedger()
    ledger.record("d1", "larkspur-standup", date(2026, 1, 7), None, "pending", "", False)
    uc, _, _, _ = _build(FakeSource(_p("d1", day=7), _t("d2", 8)), ledger=ledger)
    report = uc.execute(since=date(2026, 1, 1), dry_run=True)
    assert _outcomes(report)["d2"] == "pending"
    assert ledger.get("d2") is None


# doc-id dedup (fix 6)

def _doc(source_id, day, doc):
    return MeetingTranscript(
        source_id=source_id, meeting_title="Larkspur Standup",
        meeting_date=date(2026, 1, day),
        email_time=datetime(2026, 1, day, 9, tzinfo=timezone.utc),
        transcript=f"Ana: transcript {source_id}",
        doc_url=f"https://docs.google.com/document/d/{doc}")


def test_same_doc_in_two_emails_processed_once():
    source = FakeSource(_doc("a", 8, "DOC1"), _doc("b", 8, "DOC1"))
    uc, ledger, runs, _ = _build(source)
    report = uc.execute(since=date(2026, 1, 1))
    assert _outcomes(report) == {"a": "processed", "b": "skipped"}
    b = next(l for l in report.lines if l.source_id == "b")
    assert b.error == "same notes doc already processed"
    assert runs.transcripts == ["Ana: transcript a"]
    assert ledger.get("a").doc_id == "DOC1"
    assert ledger.get("b").status == "done"  # settled: never fetched again


def test_doc_already_done_in_earlier_run_skipped():
    ledger = InMemoryIngestLedger()
    ledger.record("old", "larkspur-standup", date(2026, 1, 7), None, "done", "", True,
                  doc_id="DOC1")
    uc, _, runs, _ = _build(FakeSource(_doc("fwd", 8, "DOC1")), ledger=ledger)
    report = uc.execute(since=date(2026, 1, 1))
    assert _outcomes(report) == {"fwd": "skipped"}
    assert runs.calls == []


# filtered by the source (fix 5)

class FilteringSource(FakeSource):
    def __init__(self, *items, filtered=()):
        super().__init__(*items)
        self.filtered = list(filtered)

    def fetch_new(self, since, exclude_ids):
        r = super().fetch_new(since, exclude_ids)
        return FetchResult(transcripts=r.transcripts, problems=r.problems,
                           filtered_ids=[f for f in self.filtered if f not in exclude_ids])

    def fetch_ids(self, ids):
        r = super().fetch_ids(ids)
        return FetchResult(transcripts=r.transcripts, problems=r.problems,
                           filtered_ids=[f for f in self.filtered if f in ids])


def test_source_filtered_ids_counted_not_recorded():
    uc, ledger, _, _ = _build(FilteringSource(_t("s", 8), filtered=["social"]))
    report = uc.execute(since=date(2026, 1, 1))
    assert report.filtered == 1 and ledger.get("social") is None
    assert _outcomes(report) == {"s": "processed"}


def test_source_filtered_retry_candidate_settled_not_missing():
    ledger = InMemoryIngestLedger()
    ledger.record("m1", "larkspur-standup", date(2026, 1, 8), None, "pending", "", False)
    uc, _, _, _ = _build(FilteringSource(filtered=["m1"]), ledger=ledger)
    report = uc.execute(since=date(2026, 1, 1))
    assert report.filtered == 1 and report.lines == []
    entry = ledger.get("m1")
    assert (entry.status, entry.attempts, entry.detail) == (
        "done", 0, "excluded by title filter")


def test_retry_id_settled_by_filter_does_not_hold_newer():
    ledger = InMemoryIngestLedger()
    ledger.record("old", "larkspur-standup", date(2026, 1, 7), None, "pending", "", False)
    source = FilteringSource(_t("new", 8), filtered=["old"])
    uc, _, _, _ = _build(source, ledger=ledger)
    report = uc.execute(since=date(2026, 1, 1))
    assert _outcomes(report) == {"new": "processed"}


# --- cross-account problem dedup ---------------------------------------------

def _done(ledger, sid, day=5):
    ledger.record(sid, "larkspur-standup", date(2026, 1, day),
                  datetime(2026, 1, day, 9, 0, tzinfo=timezone.utc), "done", "", True)


def test_no_access_copy_of_meeting_done_via_other_account_is_skipped():
    from standup_copilot.domain.usecases.ingest_transcripts import OTHER_ACCOUNT
    ledger = InMemoryIngestLedger()
    _done(ledger, "A:1")
    uc, ledger, _, _ = _build(FakeSource(_p("B:2", kind="no_access", day=5)), ledger)
    report = uc.execute(since=date(2026, 1, 1))
    (line,) = report.lines
    assert line.outcome == "skipped" and line.error == OTHER_ACCOUNT
    entry = ledger.get("B:2")
    assert entry.status == "done" and entry.attempts == 0


def test_same_run_transcript_from_other_account_dedupes_problem():
    source = FakeSource(_t("A:1", 5), _p("B:2", kind="no_access", day=5))
    uc, ledger, runs, _ = _build(source)
    report = uc.execute(since=date(2026, 1, 1))
    assert _outcomes(report) == {"A:1": "processed", "B:2": "skipped"}
    assert ledger.get("B:2").status == "done"


def test_same_account_problem_is_not_deduped():
    ledger = InMemoryIngestLedger()
    _done(ledger, "A:1")
    uc, ledger, _, _ = _build(FakeSource(_p("A:3", kind="no_access", day=5)), ledger)
    report = uc.execute(since=date(2026, 1, 1))
    assert _outcomes(report) == {"A:3": "failed"}


def test_unavailable_problem_is_not_deduped():
    ledger = InMemoryIngestLedger()
    _done(ledger, "A:1")
    uc, ledger, _, _ = _build(FakeSource(_p("B:2", kind="unavailable", day=5)), ledger)
    report = uc.execute(since=date(2026, 1, 1))
    assert _outcomes(report) == {"B:2": "pending"}


def test_dry_run_dedup_does_not_write():
    ledger = InMemoryIngestLedger()
    _done(ledger, "A:1")
    uc, ledger, _, _ = _build(FakeSource(_p("B:2", kind="no_access", day=5)), ledger)
    report = uc.execute(since=date(2026, 1, 1), dry_run=True)
    assert _outcomes(report) == {"B:2": "skipped"}
    assert ledger.get("B:2") is None


def test_same_doc_from_two_accounts_processed_once():
    url = "https://docs.google.com/document/d/SHAREDDOC123/edit"
    source = FakeSource(_t("A:1", 5, hour=9).model_copy(update={"doc_url": url}),
                        _t("B:2", 5, hour=10).model_copy(update={"doc_url": url}))
    uc, ledger, runs, _ = _build(source)
    report = uc.execute(since=date(2026, 1, 1))
    assert _outcomes(report) == {"A:1": "processed", "B:2": "skipped"}
    from standup_copilot.domain.usecases.ingest_transcripts import SAME_DOC
    assert {l.source_id: l.error for l in report.lines}["B:2"] == SAME_DOC


# --- disconnected account's settled rows (final review finding 2) ------------

SHARED_URL = "https://docs.google.com/document/d/SHAREDDOC123/edit"


def test_disconnected_accounts_pending_copy_does_not_block_other_accounts_doc():
    from standup_copilot.data.repositories.in_memory_account_store import (
        InMemoryAccountStore,
    )
    from standup_copilot.domain.entities.account import Account
    from standup_copilot.domain.usecases.disconnect_account import DisconnectAccount

    ledger = InMemoryIngestLedger()
    a_copy = _t("A:1", 5).model_copy(update={"doc_url": SHARED_URL})
    ledger.record("A:1", "larkspur-standup", a_copy.meeting_date, a_copy.email_time,
                  "pending", "waiting", False, doc_id=a_copy.doc_id)
    store = InMemoryAccountStore()
    store.add(Account(key="A", email="a@x.com"))
    assert DisconnectAccount(store, ledger).execute("A") == 1
    b_copy = _t("B:2", 5, hour=10).model_copy(update={"doc_url": SHARED_URL})
    uc, ledger, runs, _ = _build(FakeSource(b_copy), ledger=ledger)
    report = uc.execute(since=date(2026, 1, 1))
    assert _outcomes(report) == {"B:2": "processed"}
    assert runs.transcripts == ["Ana: transcript B:2"]


def test_reconnected_account_picks_up_emails_left_open_at_disconnect():
    """Regression: disconnect used to mark open rows done, so after reconnecting
    (same key) a meeting still waiting for its notes was skipped for ever."""
    from standup_copilot.data.repositories.in_memory_account_store import InMemoryAccountStore
    from standup_copilot.domain.entities.account import Account
    from standup_copilot.domain.usecases.disconnect_account import DisconnectAccount
    ledger = InMemoryIngestLedger()
    t = _t("A:1", 5)
    ledger.record("A:1", "larkspur-standup", t.meeting_date, t.email_time,
                  "pending", "waiting", False, doc_id=t.doc_id)
    store = InMemoryAccountStore()
    store.add(Account(key="A", email="a@x.com"))
    DisconnectAccount(store, ledger).execute("A")
    uc, ledger, runs, _ = _build(FakeSource(t), ledger=ledger)
    report = uc.execute(since=date(2026, 1, 1))
    assert _outcomes(report) == {"A:1": "processed"}
    assert runs.transcripts == ["Ana: transcript A:1"]


def test_disconnected_accounts_forgotten_row_does_not_dedupe_other_accounts_problem():
    ledger = InMemoryIngestLedger()
    ledger.record("A:1", "larkspur-standup", date(2026, 1, 5), None, "failed", "boom", True)
    ledger.forget_open_prefix("A:")
    uc, ledger, _, _ = _build(FakeSource(_p("B:2", kind="no_access", day=5)), ledger)
    report = uc.execute(since=date(2026, 1, 1))
    assert _outcomes(report) == {"B:2": "failed"}


# --- cross-account problem dedup: kinds and fall-through (Task 5 gaps) --------

def test_no_transcript_problem_deduped_against_other_accounts_done_meeting():
    from standup_copilot.domain.usecases.ingest_transcripts import OTHER_ACCOUNT
    ledger = InMemoryIngestLedger()
    _done(ledger, "A:1")
    old = NOW - timedelta(days=2)  # outside the pending window
    uc, ledger, _, _ = _build(
        FakeSource(_p("B:2", kind="no_transcript", day=5, email_time=old)), ledger)
    report = uc.execute(since=date(2026, 1, 1))
    (line,) = report.lines
    assert (line.outcome, line.error) == ("skipped", OTHER_ACCOUNT)
    assert ledger.get("B:2").status == "done"


def test_no_transcript_problem_inside_pending_window_is_deduped_not_pending():
    from standup_copilot.domain.usecases.ingest_transcripts import OTHER_ACCOUNT
    ledger = InMemoryIngestLedger()
    _done(ledger, "A:1")
    fresh = NOW - timedelta(hours=1)  # inside the 24 h pending window
    uc, ledger, _, _ = _build(
        FakeSource(_p("B:2", kind="no_transcript", day=5, email_time=fresh)), ledger)
    report = uc.execute(since=date(2026, 1, 1))
    (line,) = report.lines
    assert (line.outcome, line.error) == ("skipped", OTHER_ACCOUNT)
    entry = ledger.get("B:2")
    assert (entry.status, entry.attempts) == ("done", 0)


def test_unparseable_problem_with_title_and_date_is_deduped():
    from standup_copilot.domain.usecases.ingest_transcripts import OTHER_ACCOUNT
    ledger = InMemoryIngestLedger()
    _done(ledger, "A:1")
    uc, ledger, _, _ = _build(FakeSource(_p("B:2", kind="unparseable", day=5)), ledger)
    report = uc.execute(since=date(2026, 1, 1))
    (line,) = report.lines
    assert (line.outcome, line.error) == ("skipped", OTHER_ACCOUNT)


def test_problem_without_meeting_date_is_not_deduped():
    ledger = InMemoryIngestLedger()
    _done(ledger, "A:1")
    uc, ledger, _, _ = _build(FakeSource(_p("B:2", kind="no_access", day=None)), ledger)
    report = uc.execute(since=date(2026, 1, 1))
    assert _outcomes(report) == {"B:2": "failed"}
    assert ledger.get("B:2").status == "failed"


def test_problem_resolve_failure_falls_through_to_failed():
    ledger = InMemoryIngestLedger()
    ledger.record("A:1", meeting_slug("Bad Standup"), date(2026, 1, 5), None, "done", "", True)
    uc, ledger, _, _ = _build(
        FakeSource(_p("B:2", kind="no_access", title="Bad Standup", day=5)), ledger,
        resolve=_picky_resolve)
    report = uc.execute(since=date(2026, 1, 1))
    (line,) = report.lines
    assert (line.outcome, line.error) == ("failed", "ValueError: cannot resolve")
    assert ledger.get("B:2").status == "failed"
