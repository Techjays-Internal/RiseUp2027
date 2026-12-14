from collections.abc import Sequence
import math

import pytest

from utility_driven_rag_agent.gathering.application import ingestion
from utility_driven_rag_agent.gathering.domain import mail

MODEL = "ollama:embeddinggemma"
CHECKSUM = "abc"
CHARS = 4000


def _mail(number: int, body: str = "") -> mail.Message:
    return mail.Message(
        id=f"m-{number:03d}",
        thread_id="t-1",
        sent_at=f"2002-01-01T00:00:{number % 60:02d}Z",
        sender="a@example.com",
        to=("b@example.com",),
        cc=(),
        subject=f"mail {number}",
        body=body or f"body {number}",
        quoted="",
    )


MAILS = [_mail(number) for number in range(130)]


def _vector(seed: float) -> tuple[float, ...]:
    return tuple([seed] + [0.5] * (ingestion.DIMENSIONS - 1))


class Sink:
    """MailSink in memory. Can be told to fail after some calls."""

    def __init__(self) -> None:
        self.mail: dict[str, ingestion.StoredMail] = {}
        self.vectors: dict[str, ingestion.StoredVector] = {}
        self.fail_after: int | None = None
        self.calls = 0

    def _count(self) -> None:
        self.calls += 1
        if self.fail_after is not None and self.calls > self.fail_after:
            raise ConnectionError("the database went away")

    def stored_mail(self) -> dict[str, ingestion.StoredKey]:
        return {
            message_id: ingestion.StoredKey(
                mailbox=row.mailbox,
                access_scope=row.access_scope,
                source_hash=row.source_hash,
            )
            for message_id, row in self.mail.items()
        }

    def add_mail(self, rows: Sequence[ingestion.StoredMail]) -> int:
        self._count()
        new = [row for row in rows if row.message.id not in self.mail]
        self.mail.update({row.message.id: row for row in new})
        return len(new)

    def text_hashes(self, model: str) -> dict[str, str]:
        return {
            message_id: row.text_hash
            for message_id, row in self.vectors.items()
        }

    def put_vectors(
        self,
        model: str,
        rows: Sequence[ingestion.StoredVector],
        *,
        mailbox: str,
        access_scope: str,
    ) -> None:
        self._count()
        for row in rows:
            owner = self.mail.get(row.message_id)
            if owner is None or (owner.mailbox, owner.access_scope) != (
                mailbox,
                access_scope,
            ):
                raise ingestion.ConflictingMailError(row.message_id)
        self.vectors.update({row.message_id: row for row in rows})


class Cache:
    """VectorCache that holds what a test gives it."""

    def __init__(self, found: ingestion.CachedVectors | None) -> None:
        self._found = found

    def read(self, model: str) -> ingestion.CachedVectors | None:
        return self._found


class Embedder:
    """Embedder that records what it was asked, and can fail."""

    def __init__(self, size: int = ingestion.DIMENSIONS) -> None:
        self.size = size
        self.asked: list[str] = []
        self.fail_after: int | None = None

    async def embed_documents(self, texts: list[str]) -> list[list[float]]:
        if self.fail_after is not None and len(self.asked) >= self.fail_after:
            raise TimeoutError("the model went away")
        self.asked += texts
        return [[0.25] * self.size for _ in texts]


def _cache(**changes: object) -> ingestion.CachedVectors:
    values: dict[str, object] = {
        "model": MODEL,
        "mailbox_checksum": CHECKSUM,
        "dimensions": ingestion.DIMENSIONS,
        "whole": True,
        "vectors": {message.id: _vector(0.1) for message in MAILS},
    }
    return ingestion.CachedVectors.model_validate(values | changes)


class Telling(Embedder):
    """Embedder whose vector says which text it was made from."""

    async def embed_documents(self, texts: list[str]) -> list[list[float]]:
        self.asked += texts
        return [list(_made_from(text)) for text in texts]


def _made_from(text: str) -> tuple[float, ...]:
    return _vector(float(sum(text.encode()) % 9973 + 1))


async def _ingest(
    sink: Sink,
    cache: ingestion.CachedVectors | None,
    embedder: Embedder,
    messages: Sequence[mail.Message] = MAILS,
    *,
    mailbox: str = "germany-c",
    access_scope: str = "owner",
) -> ingestion.Report:
    return await ingestion.ingest(
        messages,
        mailbox=mailbox,
        access_scope=access_scope,
        model=MODEL,
        mailbox_checksum=CHECKSUM,
        text_chars=CHARS,
        sink=sink,
        cache=Cache(cache),
        embedder=embedder,
    )


async def test_a_first_import_stores_all_mail_and_takes_cached_vectors():
    sink, embedder = Sink(), Embedder()

    report = await _ingest(sink, _cache(), embedder)

    assert (report.mail_added, report.mail_already_stored) == (130, 0)
    assert report.cache == "accepted"
    assert (report.vectors_from_cache, report.vectors_embedded) == (130, 0)
    assert (report.mail_stored, report.vectors_stored) == (130, 130)
    assert embedder.asked == []
    assert sink.mail["m-007"].access_scope == "owner"


async def test_a_second_import_adds_nothing():
    sink, embedder = Sink(), Embedder()
    await _ingest(sink, _cache(), embedder)
    calls = sink.calls

    report = await _ingest(sink, _cache(), embedder)

    assert (report.mail_added, report.mail_already_stored) == (0, 130)
    assert report.vectors_already_stored == 130
    assert (report.vectors_from_cache, report.vectors_embedded) == (0, 0)
    assert (report.mail_stored, report.vectors_stored) == (130, 130)
    assert sink.calls == calls


@pytest.mark.parametrize(
    ("cache", "reason"),
    [
        (None, "no cache"),
        (_cache(model="ollama:other"), "made with ollama:other"),
        (_cache(mailbox_checksum="other"), "another mailbox file"),
        (_cache(dimensions=64), "64 dimensions"),
        (_cache(whole=False, vectors={}), "not the size"),
    ],
)
async def test_a_cache_that_cannot_be_trusted_is_rebuilt_with_the_model(
    cache: ingestion.CachedVectors | None, reason: str
):
    sink, embedder = Sink(), Embedder()

    report = await _ingest(sink, cache, embedder)

    assert report.cache.startswith("rejected: ")
    assert reason in report.cache
    assert (report.vectors_from_cache, report.vectors_embedded) == (0, 130)
    assert report.vectors_stored == 130
    assert len(embedder.asked) == 130
    assert embedder.asked[0] == "mail 0\nbody 0"


async def test_only_what_the_cache_lacks_or_spoils_is_embedded():
    vectors = {message.id: _vector(0.1) for message in MAILS}
    del vectors["m-003"]
    vectors["m-004"] = tuple([0.0] * ingestion.DIMENSIONS)
    vectors["m-005"] = _vector(math.nan)
    vectors["m-006"] = (0.1, 0.2)
    sink, embedder = Sink(), Embedder()

    report = await _ingest(sink, _cache(vectors=vectors), embedder)

    assert report.cache == "accepted"
    assert (report.vectors_from_cache, report.vectors_embedded) == (126, 4)
    assert embedder.asked == [
        f"mail {number}\nbody {number}" for number in (3, 4, 5, 6)
    ]
    assert report.vectors_stored == 130


async def test_a_stopped_embedding_goes_on_where_it_stopped():
    sink, embedder = Sink(), Embedder()
    embedder.fail_after = ingestion.EMBED_BATCH
    with pytest.raises(TimeoutError):
        await _ingest(sink, None, embedder)
    assert len(sink.vectors) == ingestion.EMBED_BATCH
    assert len(sink.mail) == 130

    embedder.fail_after = None
    report = await _ingest(sink, None, embedder)

    assert report.vectors_already_stored == ingestion.EMBED_BATCH
    assert report.vectors_embedded == 130 - ingestion.EMBED_BATCH
    assert len(embedder.asked) == 130
    assert (report.mail_stored, report.vectors_stored) == (130, 130)


async def test_a_stopped_mail_import_goes_on_without_doubles(
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.setattr(ingestion, "MAIL_BATCH", 50)
    sink, embedder = Sink(), Embedder()
    sink.fail_after = 1
    with pytest.raises(ConnectionError):
        await _ingest(sink, _cache(), embedder)
    assert len(sink.mail) == 50

    sink.fail_after = None
    report = await _ingest(sink, _cache(), embedder)

    assert (report.mail_added, report.mail_already_stored) == (80, 50)
    assert (report.mail_stored, report.vectors_stored) == (130, 130)


async def test_a_vector_stored_for_other_text_is_replaced():
    sink, embedder = Sink(), Embedder()
    await _ingest(sink, _cache(), embedder)
    old = sink.vectors["m-009"]
    sink.vectors["m-009"] = old.model_copy(update={"text_hash": "other"})

    report = await _ingest(sink, _cache(), embedder)

    assert (report.vectors_stale, report.vectors_from_cache) == (1, 1)
    assert sink.vectors["m-009"].text_hash == old.text_hash


async def test_changed_source_mail_stops_the_import_before_any_write():
    sink, embedder = Sink(), Embedder()
    await _ingest(sink, _cache(), embedder)
    calls = sink.calls
    edited = [_mail(0, "another body"), *MAILS[1:]]

    with pytest.raises(ingestion.ChangedSourceError, match="m-000"):
        await _ingest(sink, _cache(), embedder, edited)

    assert sink.calls == calls


async def test_a_model_with_vectors_of_another_size_is_an_error():
    sink = Sink()

    with pytest.raises(ingestion.WrongDimensionsError, match="64"):
        await _ingest(sink, None, Embedder(size=64))

    assert sink.vectors == {}


def test_only_the_start_of_a_long_mail_is_embedded():
    long = _mail(1, "x" * 10_000)

    assert len(ingestion.text_of(long, CHARS)) == CHARS
    assert ingestion.text_hash("a") != ingestion.text_hash("b")


# --- One id, one owner (CP1 finding, T02.1) -------------------------------


def _state(sink: Sink) -> tuple[dict[str, object], dict[str, object], int]:
    return dict(sink.mail), dict(sink.vectors), sink.calls


async def test_an_id_stored_under_another_mailbox_is_refused_before_any_write():
    sink, embedder = Sink(), Embedder()
    await _ingest(sink, _cache(), embedder)
    before = _state(sink)
    # The same ids with other text, said to belong to someone else. A
    # check of that mailbox alone finds nothing stored and goes on.
    theirs = [_mail(number, "their own text") for number in range(3)]

    with pytest.raises(ingestion.ConflictingMailError, match="m-000") as error:
        await _ingest(sink, None, embedder, theirs, mailbox="someone-else")

    assert "germany-c/owner" in str(error.value)
    assert _state(sink) == before
    assert not isinstance(error.value, ingestion.ChangedSourceError)


async def test_the_same_mail_under_another_scope_is_refused():
    sink, embedder = Sink(), Embedder()
    await _ingest(sink, _cache(), embedder)
    before = _state(sink)

    with pytest.raises(ingestion.ConflictingMailError, match="another mailbox"):
        await _ingest(sink, _cache(), embedder, access_scope="legal-hold")

    assert _state(sink) == before
    assert {row.access_scope for row in sink.mail.values()} == {"owner"}


async def test_a_new_mailbox_with_its_own_ids_is_stored_beside_the_first():
    sink, embedder = Sink(), Embedder()
    await _ingest(sink, _cache(), embedder)
    theirs = [_mail(number) for number in range(500, 503)]

    report = await _ingest(sink, None, embedder, theirs, mailbox="someone-else")

    assert (report.mail_added, report.mail_stored) == (3, 3)
    assert (report.vectors_embedded, report.vectors_stored) == (3, 3)
    assert len(sink.mail) == len(MAILS) + 3
    # The first mailbox is counted without the second one's mail.
    again = await _ingest(sink, _cache(), embedder)
    assert (again.mail_added, again.mail_stored) == (0, len(MAILS))


# --- One id, one vector (CP1 finding, T02.1) -------------------------------


async def test_every_vector_goes_to_the_mail_it_was_made_for():
    sink, embedder = Sink(), Telling()
    cached = {
        message.id: _vector(1000.0 + number)
        for number, message in enumerate(MAILS)
        if number % 3
    }

    report = await _ingest(sink, _cache(vectors=cached), embedder)

    assert report.vectors_from_cache == len(cached)
    assert report.vectors_embedded == len(MAILS) - len(cached)
    for message in MAILS:
        expected = cached.get(
            message.id, _made_from(ingestion.text_of(message, CHARS))
        )
        assert sink.vectors[message.id].vector == expected
        assert sink.vectors[message.id].text_hash == ingestion.text_hash(
            ingestion.text_of(message, CHARS)
        )


async def test_a_cache_that_lists_an_id_twice_is_not_used_at_all():
    sink, embedder = Sink(), Telling()
    # Two vectors were saved under m-000. The reader hands on neither.
    ambiguous = _cache(
        repeated_ids=("m-000",),
        vectors={message.id: _vector(0.1) for message in MAILS[1:]},
    )

    report = await _ingest(sink, ambiguous, embedder)

    assert report.cache == (
        "rejected: 1 message ids are listed more than once, first m-000"
    )
    assert (report.vectors_from_cache, report.vectors_embedded) == (
        0,
        len(MAILS),
    )
    for message in MAILS:
        assert sink.vectors[message.id].vector == _made_from(
            ingestion.text_of(message, CHARS)
        )
