from datetime import date

from standup_copilot.data.repositories.in_memory_ingest_ledger import InMemoryIngestLedger
from standup_copilot.data.repositories.in_memory_meeting_archive import InMemoryMeetingArchive
from standup_copilot.domain.usecases.backfill_archive import BackfillArchive

D1, D2 = date(2026, 11, 2), date(2026, 11, 3)


def done(ledger, sid, slug, day, doc_id):
    ledger.record(sid, slug, day, None, "done", "ok", count_attempt=True, doc_id=doc_id)


def test_archives_each_processed_meeting_once_and_is_rerunnable():
    ledger = InMemoryIngestLedger()
    done(ledger, "acc1:m1", "acme-standup", D1, "doc1")
    done(ledger, "acc2:m9", "acme-standup", D1, "doc1")  # same meeting via another mailbox
    done(ledger, "acc1:m2", "acme-standup", D2, "doc2")
    reads = []

    def read(key, doc_id):
        reads.append((key, doc_id))
        return f"Maya: notes from {doc_id}"

    archive = InMemoryMeetingArchive()
    report = BackfillArchive(ledger, archive, read).execute()
    assert report.archived == ["acme-standup/2026-11-02", "acme-standup/2026-11-03"]
    assert reads == [("acc1", "doc1"), ("acc1", "doc2")]
    assert archive.read("acme-standup/2026-11-03")[0].text == "Maya: notes from doc2"

    again = BackfillArchive(ledger, archive, read).execute()
    assert again.archived == [] and len(again.already) == 2 and len(reads) == 2


def test_falls_back_to_another_account_and_reports_problems():
    ledger = InMemoryIngestLedger()
    done(ledger, "acc1:m1", "acme-standup", D1, "doc1")
    done(ledger, "acc2:m1", "acme-standup", D1, "doc1")
    done(ledger, "acc1:m2", "other", D1, "doc2")
    done(ledger, "acc1:m3", "empty", D2, "doc3")

    def read(key, doc_id):
        if doc_id == "doc2" or key == "acc1" and doc_id == "doc1":
            raise PermissionError("403")
        return None if doc_id == "doc3" else "Omar: hello"

    report = BackfillArchive(ledger, InMemoryMeetingArchive(), read).execute()
    assert report.archived == ["acme-standup/2026-11-02"]
    assert any(p.startswith("other/2026-11-02: PermissionError") for p in report.problems)
    assert "empty/2026-11-03: Doc has no transcript" in report.problems
