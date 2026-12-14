import json
import pathlib
from typing import Any

import pytest

from utility_driven_rag_agent.gathering.domain import mail
from utility_driven_rag_agent.gathering.domain import memory
from utility_driven_rag_agent.gathering.domain import pilot
from utility_driven_rag_agent.gathering.domain import snapshots

_REPO = pathlib.Path(__file__).parents[3]
_MESSAGES = _REPO / "data" / "mailbox" / "messages.jsonl"
_FIXTURE = (
    pathlib.Path(__file__).parents[1] / "fixtures" / "memory" / "claims.json"
)

MAILBOX = "germany-c"
VERSION = "fixture-1"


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
    wanted = {span.message_id for claim in claims for span in claim.sources}
    found = {raw["id"]: _message(raw) for raw in fixture["messages"]}
    for line in _MESSAGES.read_text("utf-8").splitlines():
        raw = json.loads(line)
        if raw["id"] in wanted:
            found[raw["id"]] = _message(raw)
    return {key: found[key] for key in sorted(wanted)}


def _mails(messages: dict[str, mail.Message]) -> list[snapshots.CompiledMail]:
    return [
        snapshots.CompiledMail(
            message_id=key, source_hash=memory.source_hash(message)
        )
        for key, message in messages.items()
    ]


def _make(
    messages: dict[str, mail.Message],
    claims: list[memory.Claim],
    aliases: list[memory.Alias],
    *,
    label: str = "fixture",
) -> snapshots.Snapshot:
    return snapshots.make(
        label=label,
        mailbox=MAILBOX,
        compiler_version=VERSION,
        mails=_mails(messages),
        claims=claims,
        aliases=aliases,
    )


def _problems(
    snapshot: snapshots.Snapshot, messages: dict[str, mail.Message]
) -> list[str]:
    # The fixture's claim ids are names, not derived from content.
    return snapshots.problems(snapshot, messages, derived_ids=False)


# --- Identity -------------------------------------------------------------


def test_the_fixture_makes_a_sound_snapshot(
    messages: dict[str, mail.Message],
    claims: list[memory.Claim],
    aliases: list[memory.Alias],
):
    snapshot = _make(messages, claims, aliases)

    assert _problems(snapshot, messages) == []
    assert snapshot.snapshot_id == f"ms-{snapshot.digest[:16]}"
    assert len(snapshot.digest) == 64
    assert snapshots.info(snapshot).claim_count == len(claims) == 11
    assert snapshots.info(snapshot).mail_count == len(messages) == 11
    assert snapshots.info(snapshot).alias_count == 1


def test_the_order_things_were_given_in_does_not_change_the_snapshot(
    messages: dict[str, mail.Message],
    claims: list[memory.Claim],
    aliases: list[memory.Alias],
):
    forward = _make(messages, claims, aliases)
    backward = _make(
        dict(reversed(list(messages.items()))),
        list(reversed(claims)),
        list(reversed(aliases)),
    )

    assert backward == forward
    assert [claim.observed_at for claim in forward.claims] == sorted(
        claim.observed_at for claim in claims
    )


def test_the_label_is_a_name_and_not_part_of_the_content(
    messages: dict[str, mail.Message],
    claims: list[memory.Claim],
    aliases: list[memory.Alias],
):
    one = _make(messages, claims, aliases, label="one")
    other = _make(messages, claims, aliases, label="other")

    assert one.snapshot_id == other.snapshot_id
    assert one.digest == other.digest


def test_any_change_to_the_content_is_another_snapshot(
    messages: dict[str, mail.Message],
    claims: list[memory.Claim],
    aliases: list[memory.Alias],
):
    base = _make(messages, claims, aliases)
    reworded = claims[0].model_copy(update={"text": claims[0].text + " Soon."})
    relinked = claims[1].model_copy(
        update={"supersedes": (claims[0].claim_id,)}
    )
    first = next(iter(messages))
    edited_mail = {
        **messages,
        first: messages[first].model_copy(update={"subject": "edited"}),
    }
    variants = [
        _make(messages, [reworded, *claims[1:]], aliases),
        _make(messages, [claims[0], relinked, *claims[2:]], aliases),
        _make(messages, claims[:-1], aliases),
        _make(messages, claims, []),
        _make(edited_mail, claims, aliases),
        snapshots.make(
            label="fixture",
            mailbox=MAILBOX,
            compiler_version="fixture-2",
            mails=_mails(messages),
            claims=claims,
            aliases=aliases,
        ),
    ]

    digests = {base.digest, *(one.digest for one in variants)}
    assert len(digests) == len(variants) + 1


# --- What is refused ------------------------------------------------------


def test_a_snapshot_whose_digest_is_not_its_content_is_reported(
    messages: dict[str, mail.Message],
    claims: list[memory.Claim],
    aliases: list[memory.Alias],
):
    snapshot = _make(messages, claims, aliases)
    swapped = snapshot.model_copy(update={"claims": snapshot.claims[:-1]})

    assert _problems(swapped, messages) == [
        "the snapshot is not in its fixed order with its digest"
    ]


def test_hand_written_ids_pass_only_when_that_is_asked_for(
    messages: dict[str, mail.Message],
    claims: list[memory.Claim],
    aliases: list[memory.Alias],
):
    snapshot = _make(messages, claims, aliases)

    strict = snapshots.problems(snapshot, messages)

    assert len(strict) == len(claims)
    assert all(pilot.ID_MISMATCH in problem for problem in strict)


def test_a_compiled_id_passes_the_strict_check(
    messages: dict[str, mail.Message], claims: list[memory.Claim]
):
    base = claims[0]
    derived = base.model_copy(
        update={
            "claim_id": memory.claim_id(
                mailbox=base.mailbox,
                kind=base.kind,
                text=base.text,
                source_ids=[span.message_id for span in base.sources],
                compiler_version=base.compiler_version,
            )
        }
    )
    source = {
        span.message_id: messages[span.message_id] for span in base.sources
    }

    snapshot = _make(source, [derived], [])

    assert snapshots.problems(snapshot, source) == []


def test_mail_that_is_missing_or_changed_is_reported(
    messages: dict[str, mail.Message],
    claims: list[memory.Claim],
    aliases: list[memory.Alias],
):
    snapshot = _make(messages, claims, aliases)
    gone, changed = list(messages)[:2]
    now = {
        key: message.model_copy(update={"body": message.body + " (edited)"})
        if key == changed
        else message
        for key, message in messages.items()
        if key != gone
    }

    found = _problems(snapshot, now)

    assert f"mail {gone} is not in the mailbox" in found
    assert f"mail {changed} changed since it was compiled" in found


def test_a_claim_from_mail_outside_the_snapshot_is_reported(
    messages: dict[str, mail.Message],
    claims: list[memory.Claim],
    aliases: list[memory.Alias],
):
    outside = claims[0].sources[0].message_id
    inside = {key: one for key, one in messages.items() if key != outside}

    # The mail exists in the mailbox. It is only not part of the snapshot.
    snapshot = _make(inside, claims, [])
    found = _problems(snapshot, messages)

    assert any(
        claims[0].claim_id in problem and outside in problem
        for problem in found
    )


def test_a_quote_that_is_not_in_its_mail_is_reported(
    messages: dict[str, mail.Message],
    claims: list[memory.Claim],
    aliases: list[memory.Alias],
):
    span = claims[0].sources[0]
    moved = claims[0].model_copy(
        update={
            "sources": (
                span.model_copy(
                    update={"start": span.start + 1, "end": span.end + 1}
                ),
            )
        }
    )

    found = _problems(_make(messages, [moved, *claims[1:]], aliases), messages)

    assert found == [
        f"claim {moved.claim_id}: span in {span.message_id} is not its quote"
    ]


def test_a_claim_dated_other_than_its_mail_is_reported(
    messages: dict[str, mail.Message],
    claims: list[memory.Claim],
    aliases: list[memory.Alias],
):
    late = claims[0].model_copy(update={"observed_at": "2002-12-01T00:00:00Z"})

    found = _problems(_make(messages, [late, *claims[1:]], aliases), messages)

    assert found == [
        f"claim {late.claim_id}: observed_at is not the source's sent time"
    ]


def test_a_link_must_point_to_an_earlier_claim_of_the_snapshot(
    messages: dict[str, mail.Message],
    claims: list[memory.Claim],
    aliases: list[memory.Alias],
):
    by_id = {claim.claim_id: claim for claim in claims}
    backwards = by_id["c-fx-vol-1"].model_copy(
        update={"supersedes": ("c-fx-vol-2",)}
    )
    unknown = by_id["c-fx-keyspan"].model_copy(
        update={"cancels": ("c-not-there",)}
    )
    rest = [
        claim
        for claim in claims
        if claim.claim_id not in {"c-fx-vol-1", "c-fx-keyspan"}
    ]

    found = _problems(
        _make(messages, [backwards, unknown, *rest], aliases), messages
    )

    assert sorted(found) == [
        "claim c-fx-keyspan: link to unknown claim c-not-there",
        "claim c-fx-vol-1: link to c-fx-vol-2, which is not earlier",
    ]


def test_a_claim_of_another_mailbox_or_compiler_is_reported(
    messages: dict[str, mail.Message],
    claims: list[memory.Claim],
    aliases: list[memory.Alias],
):
    theirs = claims[0].model_copy(update={"mailbox": "someone-else"})
    older = claims[1].model_copy(update={"compiler_version": "fixture-0"})

    found = _problems(
        _make(messages, [theirs, older, *claims[2:]], aliases), messages
    )

    assert f"claim {theirs.claim_id} is of mailbox someone-else" in found
    assert f"claim {older.claim_id} is of compiler fixture-0" in found


def test_a_claim_id_or_a_mail_listed_twice_is_reported(
    messages: dict[str, mail.Message],
    claims: list[memory.Claim],
    aliases: list[memory.Alias],
):
    twice = _make(messages, [*claims, claims[0]], aliases)
    doubled = snapshots.make(
        label="fixture",
        mailbox=MAILBOX,
        compiler_version=VERSION,
        mails=[*_mails(messages), _mails(messages)[0]],
        claims=claims,
        aliases=aliases,
    )

    assert "a claim id is used twice" in _problems(twice, messages)
    assert "a mail is listed twice" in _problems(doubled, messages)


def test_an_alias_must_come_from_mail_of_the_snapshot_at_its_time(
    messages: dict[str, mail.Message],
    claims: list[memory.Claim],
    aliases: list[memory.Alias],
):
    stray = aliases[0].model_copy(update={"message_id": "m-not-there"})
    misdated = aliases[0].model_copy(
        update={"observed_at": "2001-01-01T00:00:00Z"}
    )

    found = _problems(_make(messages, claims, [stray, misdated]), messages)

    assert found == [
        "alias 'Boston Gas' is not dated as its mail m-5c247f3bc2",
        "alias 'Boston Gas' comes from m-not-there, which is not in the "
        "snapshot",
    ]
