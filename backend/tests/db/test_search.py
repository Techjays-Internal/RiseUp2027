import collections
from collections.abc import AsyncIterator, Sequence

import psycopg
import pytest

from utility_driven_rag_agent.gathering.application import ingestion
from utility_driven_rag_agent.gathering.application import pipeline
from utility_driven_rag_agent.gathering.domain import mail
from utility_driven_rag_agent.gathering.domain import retrieval
from utility_driven_rag_agent.gathering.infrastructure import embedding_index
from utility_driven_rag_agent.gathering.infrastructure.postgres import (
    connection,
)
from utility_driven_rag_agent.gathering.infrastructure.postgres import (
    mail_store,
)
from utility_driven_rag_agent.gathering.infrastructure.postgres import search

MODEL = "fake-embedder"
CUTOFF = "2002-03-01T12:00:00Z"
ABOUT = "Boston Gas capacity release of 35679 dth on the Iroquois pipeline"


class Wide(embedding_index.HashingEmbedder):
    """The fake embedder, with vectors of the size the table holds."""

    DIMENSIONS = ingestion.DIMENSIONS


class NoCache:
    def read(self, model: str) -> ingestion.CachedVectors | None:
        return None


def _mail(
    name: str, sent_at: str, body: str = ABOUT, subject: str = "capacity"
) -> mail.Message:
    return mail.Message(
        id=f"m-{name}",
        thread_id=f"t-{name}",
        sent_at=sent_at,
        sender="a@example.com",
        to=("b@example.com",),
        cc=("c@example.com",),
        subject=subject,
        body=body,
        quoted="",
    )


# All but the last two say the same thing, so nothing but eligibility
# and the message id can order them.
EARLIER = _mail("earlier", "2002-02-01T08:00:00Z")
TWIN = _mail("a-twin", "2002-02-01T08:00:00Z")
SECOND_BEFORE = _mail("second-before", "2002-03-01T11:59:59Z")
SAME_SECOND = _mail("same-second", CUTOFF)
FUTURE = _mail("future", "2002-03-02T09:00:00Z")
WEAK = _mail(
    "weak",
    "2002-01-05T08:00:00Z",
    "Lunch on Friday? Also the capacity memo.",
    "lunch",
)
OTHER = _mail(
    "other", "2002-01-06T08:00:00Z", "Tickets for the Astros game.", "Saturday"
)
MINE = [EARLIER, TWIN, SECOND_BEFORE, SAME_SECOND, FUTURE, WEAK, OTHER]
THEIRS = [_mail("their-box", "2002-02-01T08:00:00Z")]
PRIVATE = [_mail("private", "2002-02-01T08:00:00Z")]


async def _store(
    database: connection.Connection,
    messages: Sequence[mail.Message],
    mailbox: str,
    scope: str,
) -> None:
    await ingestion.ingest(
        messages,
        mailbox=mailbox,
        access_scope=scope,
        model=MODEL,
        mailbox_checksum="none",
        text_chars=embedding_index.TEXT_CHARS,
        sink=mail_store.PostgresMailSink(database),
        cache=NoCache(),
        embedder=Wide(),
    )


@pytest.fixture
async def reader(
    database: connection.Connection, empty_database_url: str
) -> AsyncIterator[search.PostgresMailSearch]:
    await _store(database, MINE, "germany-c", "owner")
    await _store(database, THEIRS, "someone-else", "owner")
    await _store(database, PRIVATE, "germany-c", "legal-hold")
    with connection.connect(empty_database_url, read_only=True) as opened:
        yield search.PostgresMailSearch(opened, embedding_model=MODEL)


def _eligible(
    cutoff: str | None = CUTOFF,
    *,
    snapshot: tuple[str, ...] | None = None,
    excluded: tuple[str, ...] = (),
    scopes: tuple[str, ...] = ("owner",),
) -> retrieval.Eligibility:
    return retrieval.Eligibility(
        mailbox="germany-c",
        access_scopes=scopes,
        cutoff=cutoff,
        snapshot_ids=snapshot,
        excluded_ids=excluded,
    )


async def _vector(text: str = ABOUT) -> list[float]:
    return await Wide().embed_query(text)


def _ids(hits: Sequence[retrieval.Hit | retrieval.Fused]) -> list[str]:
    return [hit.message_id for hit in hits]


BEFORE = ["m-a-twin", "m-earlier", "m-second-before"]


async def test_both_paths_rank_only_mail_sent_before_the_cutoff(
    reader: search.PostgresMailSearch,
):
    by_text = reader.by_text(ABOUT, _eligible(), 50)
    by_vector = reader.by_vector(await _vector(), _eligible(), 50)

    # The three that match best are tied, and come in id order.
    assert _ids(by_text)[:3] == BEFORE
    assert _ids(by_vector)[:3] == BEFORE
    for found in (_ids(by_text), _ids(by_vector)):
        assert "m-future" not in found
        assert "m-same-second" not in found
        assert "m-their-box" not in found
        assert "m-private" not in found
    assert [hit.rank for hit in by_vector] == list(range(1, len(by_vector) + 1))


async def test_mail_sent_in_the_same_second_as_the_cutoff_is_out(
    reader: search.PostgresMailSearch,
):
    one_second_later = "2002-03-01T12:00:01Z"

    at_cutoff = reader.by_text(ABOUT, _eligible(), 50)
    after_it = reader.by_text(ABOUT, _eligible(one_second_later), 50)

    assert "m-same-second" not in _ids(at_cutoff)
    assert "m-same-second" in _ids(after_it)
    assert "m-future" not in _ids(after_it)


async def test_mail_the_run_may_not_see_takes_no_place_on_a_list(
    reader: search.PostgresMailSearch,
):
    # Five mails match equally well. Only one may be seen: it is first,
    # not pushed off a list of one by the four that may not.
    only = _eligible("2002-02-01T08:00:01Z", excluded=("m-a-twin",))

    by_text = reader.by_text(ABOUT, only, 1)
    by_vector = reader.by_vector(await _vector(), only, 1)

    assert _ids(by_text) == ["m-earlier"]
    assert _ids(by_vector) == ["m-earlier"]
    assert (by_text[0].rank, by_vector[0].rank) == (1, 1)


async def test_no_cutoff_opens_the_whole_mailbox_and_no_other(
    reader: search.PostgresMailSearch,
):
    found = _ids(reader.by_vector(await _vector(), _eligible(None), 50))

    assert sorted(found) == sorted(one.id for one in MINE)


async def test_another_access_scope_is_seen_only_when_it_is_granted(
    reader: search.PostgresMailSearch,
):
    both = _eligible(scopes=("owner", "legal-hold"))

    assert "m-private" in _ids(reader.by_text(ABOUT, both, 50))
    assert "m-private" in _ids(reader.by_vector(await _vector(), both, 50))
    assert "m-private" not in _ids(reader.by_text(ABOUT, _eligible(), 50))


async def test_a_snapshot_is_all_the_mail_there_is(
    reader: search.PostgresMailSearch,
):
    # The future mail is named in the snapshot, and the cutoff still holds.
    frozen = _eligible(snapshot=("m-earlier", "m-weak", "m-future"))

    by_text = _ids(reader.by_text(ABOUT, frozen, 50))
    by_vector = _ids(reader.by_vector(await _vector(), frozen, 50))

    assert by_text == ["m-earlier", "m-weak"]
    assert by_vector == ["m-earlier", "m-weak"]
    assert reader.by_text(ABOUT, _eligible(snapshot=()), 50) == []


async def test_excluded_mail_is_found_on_no_path(
    reader: search.PostgresMailSearch,
):
    without = _eligible(excluded=("m-earlier", "m-second-before"))

    assert _ids(reader.by_text(ABOUT, without, 50))[0] == "m-a-twin"
    assert "m-earlier" not in _ids(
        reader.by_vector(await _vector(), without, 50)
    )
    assert reader.fetch(["m-earlier", "m-a-twin"], without) == [TWIN]


async def test_the_same_search_twice_gives_the_same_ranked_ids(
    reader: search.PostgresMailSearch,
):
    vector = await _vector()

    first = (
        reader.by_text(ABOUT, _eligible(), 50),
        reader.by_vector(vector, _eligible(), 50),
    )
    second = (
        reader.by_text(ABOUT, _eligible(), 50),
        reader.by_vector(vector, _eligible(), 50),
    )

    assert first == second
    assert retrieval.fuse(*first) == retrieval.fuse(*second)
    assert _ids(retrieval.fuse(*first))[:3] == BEFORE


async def test_words_rank_a_mail_with_more_of_them_higher(
    reader: search.PostgresMailSearch,
):
    found = _ids(reader.by_text(ABOUT, _eligible(), 50))

    # One word of the query is enough to be found, more words rank higher.
    assert found.index("m-earlier") < found.index("m-weak")
    assert "m-other" not in found


async def test_the_word_scores_are_the_bm25_of_the_older_keyword_search(
    database: connection.Connection, empty_database_url: str
):
    # Words that PostgreSQL neither stems nor drops, so both sides count
    # the same words.
    bodies = {
        "m-1": "tennessee zone tennessee meter",
        "m-2": "iroquois meter meter meter zone boston boston",
        "m-3": "tennessee",
        "m-4": "columbia zone transco iroquois iroquois columbia transco zone",
        "m-5": "transco",
    }
    stored = [
        _mail(name[2:], "2002-01-01T08:00:00Z", body, "transco")
        for name, body in bodies.items()
    ]
    await _store(database, stored, "germany-c", "owner")
    asked = "tennessee meter iroquois nothere"
    documents = [
        collections.Counter(mail.words(f"{one.subject} {one.body}"))
        for one in stored
    ]
    wanted = mail.scores(
        documents,
        [sum(document.values()) for document in documents],
        frozenset(mail.words(asked)),
    )

    with connection.connect(empty_database_url, read_only=True) as opened:
        reader = search.PostgresMailSearch(opened, embedding_model=MODEL)
        found = reader.by_text(asked, _eligible(), 50)

    by_id = {hit.message_id: hit.score for hit in found}
    assert set(by_id) == {"m-1", "m-2", "m-3", "m-4"}
    for one, score in zip(stored, wanted, strict=True):
        assert by_id.get(one.id, 0.0) == pytest.approx(score, rel=1e-9)
    assert _ids(found) == sorted(by_id, key=lambda one: (-by_id[one], one))


async def test_how_rare_a_word_is_counts_only_mail_the_run_may_see(
    reader: search.PostgresMailSearch,
):
    asked = "astros capacity memo"
    # The same five mails, chosen in two ways: by the cutoff, and by name.
    # Mail from the future, of another mailbox and of another scope is in
    # the table both times and must change no score.
    by_cutoff = reader.by_text(asked, _eligible(), 50)
    by_name = reader.by_text(
        asked,
        _eligible(
            None,
            snapshot=(
                "m-earlier",
                "m-a-twin",
                "m-second-before",
                "m-weak",
                "m-other",
            ),
        ),
        50,
    )

    assert len(by_cutoff) == 5
    assert by_cutoff == by_name
    # With no cutoff two more mails count, and the scores move with them.
    wider = {
        hit.message_id: hit.score
        for hit in reader.by_text(asked, _eligible(None), 50)
    }
    narrow = {hit.message_id: hit.score for hit in by_cutoff}
    assert len(wider) == 7
    assert wider["m-weak"] != pytest.approx(narrow["m-weak"])


async def test_a_rare_word_outranks_many_common_ones(
    reader: search.PostgresMailSearch,
):
    # "capacity" is in almost every mail here, "astros" in one.
    found = _ids(reader.by_text("capacity capacity astros", _eligible(), 50))

    assert found[0] == "m-other"


async def test_a_query_with_no_searchable_words_finds_nothing(
    reader: search.PostgresMailSearch,
):
    assert reader.by_text("", _eligible(), 50) == []
    assert reader.by_text("the and of to", _eligible(), 50) == []


async def test_query_text_is_data_and_not_search_syntax(
    reader: search.PostgresMailSearch,
):
    odd = "capacity & | ! ( ) : * <-> 'release' \\ ; DROP TABLE source_mail --"

    found = _ids(reader.by_text(odd, _eligible(), 50))

    assert found[:3] == BEFORE
    assert "m-weak" in found


async def test_fetch_gives_eligible_mail_back_as_stored_in_the_asked_order(
    reader: search.PostgresMailSearch,
):
    asked = ["m-weak", "m-future", "m-earlier", "m-their-box", "m-none"]

    assert reader.fetch(asked, _eligible()) == [WEAK, EARLIER]
    assert reader.fetch([], _eligible()) == []


async def test_the_search_connection_cannot_change_the_mail(
    empty_database_url: str, database: connection.Connection
):
    await _store(database, [EARLIER], "germany-c", "owner")

    with connection.connect(empty_database_url, read_only=True) as opened:
        with pytest.raises(psycopg.errors.ReadOnlySqlTransaction):
            opened.execute(
                b"INSERT INTO mail_vector VALUES ('m-earlier', 'x', 'h', NULL)"
            )
        # The connection is still usable for reading.
        reader = search.PostgresMailSearch(opened, embedding_model=MODEL)
        assert _ids(reader.by_text(ABOUT, _eligible(), 5)) == ["m-earlier"]


async def test_a_database_error_is_reported_as_a_search_error(
    empty_database_url: str,
):
    # No tables: the migrations were not applied to this database.
    with connection.connect(empty_database_url, read_only=True) as opened:
        reader = search.PostgresMailSearch(opened, embedding_model=MODEL)

        with pytest.raises(pipeline.SearchError, match="UndefinedTable"):
            reader.by_text(ABOUT, _eligible(), 5)
