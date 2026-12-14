from collections.abc import Sequence
import json
import pathlib
from typing import Any

import psycopg
from psycopg import errors
import pytest

from utility_driven_rag_agent.gathering.application import ingestion
from utility_driven_rag_agent.gathering.application import (
    memory_store as memory_use,
)
from utility_driven_rag_agent.gathering.domain import mail
from utility_driven_rag_agent.gathering.domain import memory
from utility_driven_rag_agent.gathering.domain import snapshots
from utility_driven_rag_agent.gathering.infrastructure.postgres import (
    connection,
)
from utility_driven_rag_agent.gathering.infrastructure.postgres import (
    mail_store,
)
from utility_driven_rag_agent.gathering.infrastructure.postgres import (
    memory_store,
)

_REPO = pathlib.Path(__file__).parents[3]
_MESSAGES = _REPO / "data" / "mailbox" / "messages.jsonl"
_CASES = _REPO / "evals" / "cases.jsonl"
_FIXTURE = (
    pathlib.Path(__file__).parents[1] / "fixtures" / "memory" / "claims.json"
)

MAILBOX = "germany-c"
SCOPES = ("owner",)
VERSION = "fixture-1"
# The trigger A1 and E1 share, and its time.
TRIGGER = "m-80a445803f"
CUTOFF = "2002-06-25T20:16:35Z"
ROOMY = 10_000
TABLES = (
    "memory_snapshot",
    "memory_mail",
    "claim",
    "claim_source",
    "claim_link",
    "claim_alias",
)


def _message(raw: dict[str, Any]) -> mail.Message:
    return mail.Message(
        id=raw["id"],
        thread_id=raw["thread_id"],
        sent_at=raw["sent_at"],
        sender=raw["from"],
        to=tuple(raw["to"]),
        cc=tuple(raw["cc"]),
        subject=raw["subject"],
        body=raw["body"],
        quoted=raw["quoted"],
    )


@pytest.fixture(scope="module")
def fixture() -> dict[str, Any]:
    return json.loads(_FIXTURE.read_text("utf-8"))


@pytest.fixture(scope="module")
def claims(fixture: dict[str, Any]) -> list[memory.Claim]:
    return [memory.Claim.model_validate(raw) for raw in fixture["claims"]]


@pytest.fixture(scope="module")
def aliases(fixture: dict[str, Any]) -> list[memory.Alias]:
    return [memory.Alias.model_validate(raw) for raw in fixture["aliases"]]


@pytest.fixture(scope="module")
def messages(
    fixture: dict[str, Any], claims: list[memory.Claim]
) -> dict[str, mail.Message]:
    """The source mail of every fixture claim, and the shared trigger."""
    wanted = {span.message_id for claim in claims for span in claim.sources}
    wanted.add(TRIGGER)
    found = {raw["id"]: _message(raw) for raw in fixture["messages"]}
    for line in _MESSAGES.read_text("utf-8").splitlines():
        raw = json.loads(line)
        if raw["id"] in wanted:
            found[raw["id"]] = _message(raw)
    return {key: found[key] for key in sorted(wanted)}


def _put_mail(
    database: connection.Connection,
    rows: Sequence[mail.Message],
    *,
    mailbox: str = MAILBOX,
    scope: str = "owner",
) -> None:
    mail_store.PostgresMailSink(database).add_mail(
        [
            ingestion.StoredMail(
                message=message,
                mailbox=mailbox,
                access_scope=scope,
                source_hash=memory.source_hash(message),
            )
            for message in rows
        ]
    )


def _snapshot(
    messages: dict[str, mail.Message],
    claims: Sequence[memory.Claim],
    aliases: Sequence[memory.Alias],
    *,
    label: str = "fixture",
) -> snapshots.Snapshot:
    used = {span.message_id for claim in claims for span in claim.sources}
    used.update(alias.message_id for alias in aliases)
    return snapshots.make(
        label=label,
        mailbox=MAILBOX,
        compiler_version=VERSION,
        mails=[
            snapshots.CompiledMail(
                message_id=key, source_hash=memory.source_hash(messages[key])
            )
            for key in sorted(used)
        ],
        claims=claims,
        aliases=aliases,
    )


def _save(
    store: memory_store.PostgresMemoryStore,
    snapshot: snapshots.Snapshot,
    messages: dict[str, mail.Message],
) -> bool:
    # The fixture's claim ids are names, not derived from content.
    return memory_use.store_snapshot(
        store, snapshot, messages, derived_ids=False
    )


@pytest.fixture
def store(
    database: connection.Connection, messages: dict[str, mail.Message]
) -> memory_store.PostgresMemoryStore:
    _put_mail(database, list(messages.values()))
    return memory_store.PostgresMemoryStore(database)


@pytest.fixture
def stored(
    store: memory_store.PostgresMemoryStore,
    messages: dict[str, mail.Message],
    claims: list[memory.Claim],
    aliases: list[memory.Alias],
) -> snapshots.Snapshot:
    snapshot = _snapshot(messages, claims, aliases)
    assert _save(store, snapshot, messages) is True
    return snapshot


def _count(database: connection.Connection, table: str) -> int:
    row = database.execute(
        f"SELECT count(*) AS n FROM {table}".encode()
    ).fetchone()
    database.commit()
    assert row is not None
    return row["n"]


def _counts(database: connection.Connection) -> dict[str, int]:
    return {table: _count(database, table) for table in TABLES}


def _view(
    store: memory_store.PostgresMemoryStore,
    snapshot_id: str,
    cutoff: str,
    *,
    mailbox: str = MAILBOX,
    scopes: tuple[str, ...] = SCOPES,
) -> snapshots.View:
    return store.view(
        snapshot_id, mailbox=mailbox, access_scopes=scopes, cutoff=cutoff
    )


def _request(
    keys: memory.Keys, *, cutoff: str = CUTOFF, allowance: int = ROOMY
) -> memory.SliceRequest:
    return memory.SliceRequest(
        mailbox=MAILBOX,
        access_scopes=SCOPES,
        cutoff=cutoff,
        keys=keys,
        allowance_tokens=allowance,
        compiler_version=VERSION,
    )


def _ids(found: memory.Slice) -> list[str]:
    return [entry.claim.claim_id for entry in found.entries]


# --- T05.1: versioned claims and their sources ---------------------------


def test_a_snapshot_is_stored_whole_and_read_back_as_it_was(
    database: connection.Connection,
    store: memory_store.PostgresMemoryStore,
    stored: snapshots.Snapshot,
):
    view = _view(store, stored.snapshot_id, "2100-01-01T00:00:00Z")

    assert view.claims == stored.claims
    assert view.aliases == stored.aliases
    assert store.load(stored.snapshot_id) == stored
    assert store.load("ms-missing") is None
    assert store.find(stored.snapshot_id) == snapshots.info(stored)
    assert store.labelled("fixture") == [snapshots.info(stored)]
    assert store.mail_ids(stored.snapshot_id) == tuple(
        one.message_id for one in stored.mails
    )
    assert _counts(database) == {
        "memory_snapshot": 1,
        "memory_mail": 11,
        "claim": 11,
        "claim_source": sum(len(claim.sources) for claim in stored.claims),
        "claim_link": 2,
        "claim_alias": 1,
    }


def test_storing_the_same_snapshot_again_adds_nothing(
    database: connection.Connection,
    store: memory_store.PostgresMemoryStore,
    stored: snapshots.Snapshot,
    messages: dict[str, mail.Message],
):
    before = _counts(database)
    renamed = snapshots.make(
        label="another name",
        mailbox=stored.mailbox,
        compiler_version=stored.compiler_version,
        mails=stored.mails,
        claims=reversed(stored.claims),
        aliases=stored.aliases,
    )

    assert _save(store, stored, messages) is False
    assert _save(store, renamed, messages) is False
    assert _counts(database) == before
    assert store.labelled("another name") == []


def test_every_claim_is_dated_as_the_mail_it_comes_from(
    database: connection.Connection, stored: snapshots.Snapshot
):
    rows = database.execute(
        """
        SELECT c.claim_id, c.observed_at, max(m.sent_at) AS sent_at,
               count(*) AS sources
        FROM claim c
        JOIN claim_source s USING (snapshot_id, claim_id)
        JOIN source_mail m USING (message_id)
        GROUP BY c.claim_id, c.observed_at
        """
    ).fetchall()
    database.commit()

    assert len(rows) == len(stored.claims)
    assert all(row["observed_at"] == row["sent_at"] for row in rows)


def test_every_stored_source_is_the_text_of_its_mail(
    database: connection.Connection, stored: snapshots.Snapshot
):
    row = database.execute(
        """
        SELECT count(*) AS spans,
               count(*) FILTER (WHERE s.quote = substr(
                   CASE s.field WHEN 'subject' THEN m.subject
                                WHEN 'body' THEN m.body
                                ELSE m.quoted END,
                   s.start_at + 1, s.end_at - s.start_at
               )) AS exact
        FROM claim_source s JOIN source_mail m USING (message_id)
        """
    ).fetchone()
    database.commit()

    assert row is not None
    assert row["spans"] == row["exact"] > 0


def test_a_correction_changes_what_holds_and_keeps_the_old_version(
    database: connection.Connection,
    store: memory_store.PostgresMemoryStore,
    stored: snapshots.Snapshot,
):
    key = stored.snapshot_id
    keys = memory.Keys(reference_numbers=("451022",))
    # Between the first amount (May 1) and its correction (May 10).
    before = "2001-05-05T00:00:00Z"
    after = "2001-05-20T00:00:00Z"

    def state(cutoff: str) -> dict[str, memory.ClaimStatus]:
        return memory_use.states(
            store, key, mailbox=MAILBOX, access_scopes=SCOPES, cutoff=cutoff
        )

    def shown(cutoff: str) -> list[str]:
        return _ids(
            memory_use.slice_for(store, key, _request(keys, cutoff=cutoff))
        )

    assert state(before)["c-fx-vol-1"] is memory.ClaimStatus.ACTIVE
    assert "c-fx-vol-2" not in state(before)
    assert shown(before) == ["c-fx-vol-1"]

    assert state(after)["c-fx-vol-1"] is memory.ClaimStatus.SUPERSEDED
    assert state(after)["c-fx-vol-2"] is memory.ClaimStatus.ACTIVE
    assert shown(after) == ["c-fx-vol-2"]

    # Both versions are rows, and the link sits on the later one.
    kept = database.execute(
        "SELECT claim_id, claim_text FROM claim "
        "WHERE claim_id LIKE 'c-fx-vol-%%' ORDER BY claim_id"
    ).fetchall()
    link = database.execute(
        "SELECT claim_id, relation, target_id FROM claim_link "
        "WHERE target_id = 'c-fx-vol-1'"
    ).fetchall()
    database.commit()
    assert [row["claim_id"] for row in kept] == ["c-fx-vol-1", "c-fx-vol-2"]
    assert "5,000 dth/d" in kept[0]["claim_text"]
    assert link == [
        {
            "claim_id": "c-fx-vol-2",
            "relation": "supersedes",
            "target_id": "c-fx-vol-1",
        }
    ]
    # Asking again about the earlier time still gives the earlier answer.
    assert shown(before) == ["c-fx-vol-1"]


def test_a_cancellation_counts_only_once_it_was_observed(
    store: memory_store.PostgresMemoryStore, stored: snapshots.Snapshot
):
    def state(cutoff: str) -> dict[str, memory.ClaimStatus]:
        return memory_use.states(
            store,
            stored.snapshot_id,
            mailbox=MAILBOX,
            access_scopes=SCOPES,
            cutoff=cutoff,
        )

    # Committed on July 1, withdrawn on July 3.
    between = state("2001-07-02T00:00:00Z")
    later = state("2001-07-04T00:00:00Z")

    assert between["c-fx-commit"] is memory.ClaimStatus.ACTIVE
    assert "c-fx-cancel" not in between
    assert later["c-fx-commit"] is memory.ClaimStatus.CANCELLED


def test_stored_memory_cannot_be_changed_or_removed(
    database: connection.Connection, stored: snapshots.Snapshot
):
    before = _counts(database)
    for table in TABLES:
        for statement in (
            f"UPDATE {table} SET snapshot_id = snapshot_id",
            f"DELETE FROM {table}",
            f"TRUNCATE {table} CASCADE",
        ):
            with pytest.raises(errors.RaiseException, match="write-once"):
                database.execute(statement.encode())
            database.rollback()

    assert _counts(database) == before


def test_a_snapshot_with_a_problem_is_refused_and_nothing_is_stored(
    database: connection.Connection,
    store: memory_store.PostgresMemoryStore,
    messages: dict[str, mail.Message],
    claims: list[memory.Claim],
    aliases: list[memory.Alias],
):
    span = claims[0].sources[0]
    misquoted = claims[0].model_copy(
        update={
            "sources": (span.model_copy(update={"quote": "not in the mail"}),)
        }
    )
    snapshot = _snapshot(messages, [misquoted, *claims[1:]], aliases)

    with pytest.raises(memory_use.InvalidSnapshotError) as refused:
        _save(store, snapshot, messages)

    assert refused.value.problems == [
        f"claim {misquoted.claim_id}: span in {span.message_id} is not "
        "its quote"
    ]
    assert set(_counts(database).values()) == {0}


def test_the_database_itself_refuses_a_source_outside_the_snapshot(
    database: connection.Connection,
    store: memory_store.PostgresMemoryStore,
    messages: dict[str, mail.Message],
    claims: list[memory.Claim],
    aliases: list[memory.Alias],
):
    # Saved past the check, to see what the tables alone hold to.
    whole = _snapshot(messages, claims, aliases)
    short = whole.model_copy(update={"mails": whole.mails[1:]})

    with pytest.raises(psycopg.errors.ForeignKeyViolation):
        store.save(short)
    database.rollback()

    # The header and the claims before the bad row went with it.
    assert set(_counts(database).values()) == {0}


def test_a_snapshot_needs_its_mail_to_be_stored(
    database: connection.Connection,
    messages: dict[str, mail.Message],
    claims: list[memory.Claim],
    aliases: list[memory.Alias],
):
    # No source mail was imported into this database.
    store = memory_store.PostgresMemoryStore(database)

    with pytest.raises(psycopg.errors.ForeignKeyViolation):
        store.save(_snapshot(messages, claims, aliases))
    database.rollback()

    assert set(_counts(database).values()) == {0}


def test_reading_needs_no_right_to_write(
    empty_database_url: str,
    stored: snapshots.Snapshot,
    messages: dict[str, mail.Message],
    claims: list[memory.Claim],
):
    with connection.connect(empty_database_url, read_only=True) as opened:
        reader = memory_store.PostgresMemoryStore(opened)

        found = memory_use.slice_for(
            reader,
            stored.snapshot_id,
            _request(memory.Keys(reference_numbers=("451022",))),
        )
        other = _snapshot(messages, claims[:3], [], label="smaller")
        with pytest.raises(errors.ReadOnlySqlTransaction):
            reader.save(other)

    assert _ids(found) == ["c-fx-vol-2"]


def test_an_unknown_snapshot_is_an_error_and_not_an_empty_memory(
    store: memory_store.PostgresMemoryStore, stored: snapshots.Snapshot
):
    with pytest.raises(memory_use.UnknownSnapshotError, match="ms-missing"):
        memory_use.slice_for(store, "ms-missing", _request(memory.Keys()))
    with pytest.raises(ValueError, match="compiler"):
        memory_use.slice_for(
            store,
            stored.snapshot_id,
            _request(memory.Keys()).model_copy(
                update={"compiler_version": "fixture-2"}
            ),
        )


def test_ids_come_back_in_the_order_python_gives_them(
    database: connection.Connection,
    store: memory_store.PostgresMemoryStore,
    messages: dict[str, mail.Message],
    claims: list[memory.Claim],
):
    # Same mail, same second, ids that differ in case and punctuation: a
    # database with a language's ordering rules sorts these another way.
    base = claims[0]
    names = ["c_b", "c-a", "C-z", "c-B", "c.a", "ca"]
    twins = [
        base.model_copy(
            update={"claim_id": name, "text": f"{base.text} ({name})"}
        )
        for name in names
    ]
    snapshot = _snapshot(messages, twins, [], label="order")
    assert _save(store, snapshot, messages) is True

    loaded = store.load(snapshot.snapshot_id)
    view = _view(store, snapshot.snapshot_id, CUTOFF)

    assert loaded == snapshot
    assert [claim.claim_id for claim in view.claims] == sorted(names)
    assert snapshots.problems(snapshot, messages, derived_ids=False) == []


def test_content_that_no_longer_matches_its_digest_is_noticed(
    database: connection.Connection,
    store: memory_store.PostgresMemoryStore,
    stored: snapshots.Snapshot,
    messages: dict[str, mail.Message],
):
    # Someone with the right to switch the guard off edits a stored claim.
    database.execute("ALTER TABLE claim DISABLE TRIGGER claim_no_change")
    database.execute(
        "UPDATE claim SET body = replace(body, '35,465', '99,999') "
        "WHERE claim_id = 'c-e1-term'"
    )
    database.execute("ALTER TABLE claim ENABLE TRIGGER claim_no_change")
    database.commit()

    loaded = store.load(stored.snapshot_id)

    assert loaded is not None
    assert loaded.digest == stored.digest
    assert loaded != stored
    assert (
        "the snapshot is not in its fixed order with its digest"
        in snapshots.problems(loaded, messages, derived_ids=False)
    )


# --- T05.2: the slice, read from the database ----------------------------


def _event(
    store: memory_store.PostgresMemoryStore,
    snapshot_id: str,
    trigger: mail.Message,
    *,
    cutoff: str = CUTOFF,
    allowance: int = ROOMY,
    scopes: tuple[str, ...] = SCOPES,
    mailbox: str = MAILBOX,
) -> memory.Slice:
    return memory_use.event_slice(
        store,
        snapshot_id,
        trigger=trigger,
        mailbox=mailbox,
        access_scopes=scopes,
        cutoff=cutoff,
        allowance_tokens=allowance,
    )


def _case(case_id: str) -> dict[str, Any]:
    for line in _CASES.read_text("utf-8").splitlines():
        raw = json.loads(line)
        if raw["case_id"] == case_id:
            return raw
    raise AssertionError(f"no case {case_id}")


def test_a1_and_e1_start_from_the_same_slice(
    store: memory_store.PostgresMemoryStore,
    stored: snapshots.Snapshot,
    messages: dict[str, mail.Message],
):
    a1, e1 = _case("A1"), _case("E1")
    assert a1["goal"] != e1["goal"]

    slices = [
        _event(
            store,
            stored.snapshot_id,
            messages[case["trigger_id"]],
            cutoff=case["as_of"],
        )
        for case in (a1, e1)
    ]

    assert slices[0] == slices[1]
    # The hidden request (A1) and the owner's own amount (E1) are both in.
    assert {"c-a1-request", "c-e1-term"} <= set(_ids(slices[0]))
    # The trigger says 35,679. Memory holds 35,465 for the same contract.
    amounts = {
        quantity.value
        for entry in slices[0].entries
        for quantity in entry.claim.keys.quantities
    }
    assert "35465" in amounts


def test_the_database_slice_is_the_slice_of_the_same_claims_in_memory(
    store: memory_store.PostgresMemoryStore,
    stored: snapshots.Snapshot,
    messages: dict[str, mail.Message],
    claims: list[memory.Claim],
    aliases: list[memory.Alias],
):
    trigger = messages[TRIGGER]
    known = memory.vocabulary(claims, aliases, CUTOFF)
    request = _request(memory.trigger_keys(trigger, known))

    from_rows = _event(store, stored.snapshot_id, trigger)
    # The claims in the order of the fixture file, never stored.
    in_memory = memory.select_slice(request, claims, aliases)

    assert from_rows == in_memory
    assert from_rows.entries


def test_the_same_question_gives_the_same_slice_every_time(
    empty_database_url: str,
    store: memory_store.PostgresMemoryStore,
    stored: snapshots.Snapshot,
    messages: dict[str, mail.Message],
):
    first = _event(store, stored.snapshot_id, messages[TRIGGER])
    again = _event(store, stored.snapshot_id, messages[TRIGGER])
    with connection.connect(empty_database_url, read_only=True) as opened:
        elsewhere = _event(
            memory_store.PostgresMemoryStore(opened),
            stored.snapshot_id,
            messages[TRIGGER],
        )

    assert first == again == elsewhere
    assert first.digest == elsewhere.digest


def test_an_alias_links_names_only_after_the_mail_that_gives_it(
    store: memory_store.PostgresMemoryStore, stored: snapshots.Snapshot
):
    # "Boston Gas" is Keyspan, said in mail of 2002-03-27 17:38:19.
    keys = memory.Keys(organizations=("Boston Gas",))
    learned = "2002-03-27T17:38:19Z"

    def found(cutoff: str) -> memory.Slice:
        return memory_use.slice_for(
            store, stored.snapshot_id, _request(keys, cutoff=cutoff)
        )

    at_that_second = _view(store, stored.snapshot_id, learned)
    a_second_later = _view(store, stored.snapshot_id, "2002-03-27T17:38:20Z")

    assert at_that_second.aliases == ()
    assert len(a_second_later.aliases) == 1
    # A claim that only says "Keyspan" is reached through the alias.
    assert "c-fx-keyspan" not in found(learned).matched_ids
    assert "c-fx-keyspan" in found("2002-03-27T17:38:20Z").matched_ids


def test_a_claim_observed_at_the_cutoff_second_is_not_read(
    store: memory_store.PostgresMemoryStore, stored: snapshots.Snapshot
):
    request_time = "2002-03-27T17:38:19Z"

    def ids(cutoff: str) -> set[str]:
        return {
            claim.claim_id
            for claim in _view(store, stored.snapshot_id, cutoff).claims
        }

    assert "c-a1-request" not in ids(request_time)
    assert "c-a1-request" in ids("2002-03-27T17:38:20Z")


@pytest.mark.parametrize(
    "cutoff",
    [
        "2002-03-27T12:38:19-05:00",
        "2002-03-27T17:38:19+00:00",
        "2002-03-27 17:38:19Z",
        "2002-03-27T17:38:19.000Z",
        "2002-03-27",
        "",
    ],
)
def test_a_cutoff_written_another_way_is_refused_not_compared(
    store: memory_store.PostgresMemoryStore,
    stored: snapshots.Snapshot,
    messages: dict[str, mail.Message],
    cutoff: str,
):
    # Times are compared as text, which is only right in one form.
    with pytest.raises(ValueError, match="not of the form"):
        _event(store, stored.snapshot_id, messages[TRIGGER], cutoff=cutoff)
    with pytest.raises(ValueError, match="not of the form"):
        memory_use.states(
            store,
            stored.snapshot_id,
            mailbox=MAILBOX,
            access_scopes=SCOPES,
            cutoff=cutoff,
        )
    with pytest.raises(ValueError, match="not of the form"):
        _request(memory.Keys(), cutoff=cutoff)


def test_two_amounts_for_one_contract_both_stay_in_the_slice(
    store: memory_store.PostgresMemoryStore,
    stored: snapshots.Snapshot,
    messages: dict[str, mail.Message],
    claims: list[memory.Claim],
    aliases: list[memory.Alias],
):
    by_id = {claim.claim_id: claim for claim in claims}
    term = by_id["c-e1-term"]
    span = term.sources[0]
    # A second claim from the same sentence, with another amount and no
    # link to the first: nothing says which of the two is right.
    other = term.model_copy(
        update={
            "claim_id": "c-e1-other-amount",
            "text": "The Boston Gas capacity on contract 125008 is 35,679.",
            "keys": term.keys.model_copy(
                update={
                    "quantities": (memory.Quantity(value="35,679", unit="dth"),)
                }
            ),
            "sources": (span,),
        }
    )
    both = _snapshot(messages, [*claims, other], aliases, label="conflict")
    assert _save(store, both, messages) is True

    found = memory_use.slice_for(
        store, both.snapshot_id, _request(memory.Keys(contract_ids=("125008",)))
    )

    assert {"c-e1-term", "c-e1-other-amount"} <= set(_ids(found))
    assert found.duplicate_ids == ()
    assert {
        quantity.value
        for entry in found.entries
        for quantity in entry.claim.keys.quantities
    } >= {"35465", "35679"}


def test_a_repeat_is_left_out_and_the_order_is_fixed(
    store: memory_store.PostgresMemoryStore,
    messages: dict[str, mail.Message],
    claims: list[memory.Claim],
    aliases: list[memory.Alias],
):
    by_id = {claim.claim_id: claim for claim in claims}
    request = by_id["c-a1-request"]
    # The same words again, read from the same sentence under another id.
    again = request.model_copy(update={"claim_id": "c-a1-request-again"})
    snapshot = _snapshot(messages, [*claims, again], aliases, label="repeat")
    assert _save(store, snapshot, messages) is True
    keys = memory.Keys(people=("Liz Danehy",))

    found = memory_use.slice_for(store, snapshot.snapshot_id, _request(keys))

    # Same routes, same time: the id decides, so the lower id is kept.
    assert found.matched_ids[:2] == ("c-a1-request", "c-a1-request-again")
    assert found.duplicate_ids == ("c-a1-request-again",)
    assert "c-a1-request-again" not in _ids(found)


def test_the_allowance_keeps_the_front_of_the_order(
    store: memory_store.PostgresMemoryStore,
    stored: snapshots.Snapshot,
    messages: dict[str, mail.Message],
):
    whole = _event(store, stored.snapshot_id, messages[TRIGGER])
    assert len(whole.entries) >= 3
    room = sum(entry.tokens for entry in whole.entries[:2])

    exact = _event(store, stored.snapshot_id, messages[TRIGGER], allowance=room)
    one_less = _event(
        store, stored.snapshot_id, messages[TRIGGER], allowance=room - 1
    )
    none = _event(store, stored.snapshot_id, messages[TRIGGER], allowance=0)

    assert exact.entries == whole.entries[:2]
    assert exact.tokens == room
    assert one_less.entries == whole.entries[:1]
    assert none.entries == ()
    # What matched does not depend on how much room there was.
    assert exact.matched_ids == one_less.matched_ids == whole.matched_ids


def test_another_mailbox_or_scope_reads_nothing(
    store: memory_store.PostgresMemoryStore,
    stored: snapshots.Snapshot,
    messages: dict[str, mail.Message],
):
    trigger = messages[TRIGGER]

    for mailbox, scopes in (
        ("someone-else", SCOPES),
        (MAILBOX, ("legal-hold",)),
        (MAILBOX, ()),
    ):
        view = _view(
            store, stored.snapshot_id, CUTOFF, mailbox=mailbox, scopes=scopes
        )
        found = _event(
            store,
            stored.snapshot_id,
            trigger,
            mailbox=mailbox,
            scopes=scopes,
        )
        assert view.claims == ()
        assert view.aliases == ()
        assert found.entries == ()
        assert found.matched_ids == ()


def test_mail_that_arrives_later_changes_nothing_about_an_earlier_slice(
    database: connection.Connection,
    store: memory_store.PostgresMemoryStore,
    stored: snapshots.Snapshot,
    messages: dict[str, mail.Message],
    claims: list[memory.Claim],
    aliases: list[memory.Alias],
):
    # A mail of the day after the trigger: it corrects the owner's
    # amount, renames the counterparty and asks for something new.
    body = (
        "Correction: the term volume on contract 125008 is 36,000 dth.\n"
        "Keyspan now trades as National Grid.\n"
        "Liz Danehy asked for the release paperwork by Friday."
    )
    late = mail.Message(
        id="m-fx-late",
        thread_id=messages[TRIGGER].thread_id,
        sent_at="2002-06-26T09:00:00Z",
        sender=messages[TRIGGER].sender,
        to=messages[TRIGGER].to,
        cc=(),
        subject=messages[TRIGGER].subject,
        body=body,
        quoted="",
    )

    def span(quote: str) -> memory.SourceSpan:
        start = body.index(quote)
        return memory.SourceSpan(
            message_id=late.id,
            field="body",
            start=start,
            end=start + len(quote),
            quote=quote,
        )

    by_id = {claim.claim_id: claim for claim in claims}
    correction = by_id["c-e1-term"].model_copy(
        update={
            "claim_id": "c-late-term",
            "text": "The term volume on contract 125008 is 36,000 dth.",
            "observed_at": late.sent_at,
            "sources": (span("the term volume on contract 125008 is 36,000"),),
            "supersedes": ("c-e1-term",),
        }
    )
    request = by_id["c-a1-request"].model_copy(
        update={
            "claim_id": "c-late-request",
            "text": "Liz Danehy asked for the release paperwork by Friday.",
            "observed_at": late.sent_at,
            "sources": (span("Liz Danehy asked for the release paperwork"),),
        }
    )
    renamed = memory.Alias(
        route=memory.Route.ORGANIZATION,
        alias="National Grid",
        canonical="Keyspan",
        observed_at=late.sent_at,
        message_id=late.id,
    )
    _put_mail(database, [late])
    grown_mail = {**messages, late.id: late}
    grown = _snapshot(
        grown_mail,
        [*claims, correction, request],
        [*aliases, renamed],
        label="grown",
    )
    assert _save(store, grown, grown_mail) is True
    assert grown.snapshot_id != stored.snapshot_id
    trigger = messages[TRIGGER]

    # At the trigger's time, the grown memory answers as the old one did.
    old_view = _view(store, stored.snapshot_id, CUTOFF)
    new_view = _view(store, grown.snapshot_id, CUTOFF)
    old_slice = _event(store, stored.snapshot_id, trigger)
    new_slice = _event(store, grown.snapshot_id, trigger)

    assert new_view == old_view
    assert new_slice.entries == old_slice.entries
    assert new_slice.matched_ids == old_slice.matched_ids
    assert new_slice.digest == old_slice.digest
    assert "c-e1-term" in _ids(new_slice)

    # After the late mail, the grown memory knows more, and the snapshot
    # stored first still does not.
    after = "2002-06-27T00:00:00Z"
    later_slice = _event(store, grown.snapshot_id, trigger, cutoff=after)
    assert "c-late-term" in _ids(later_slice)
    assert "c-e1-term" not in later_slice.matched_ids
    assert "c-late-request" in _ids(later_slice)
    assert _event(store, stored.snapshot_id, trigger, cutoff=after) == old_slice
    assert _view(store, stored.snapshot_id, after) == old_view
