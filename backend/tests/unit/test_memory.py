import json
import pathlib
from typing import Any

import pytest

from utility_driven_rag_agent.gathering.domain import briefs
from utility_driven_rag_agent.gathering.domain import mail
from utility_driven_rag_agent.gathering.domain import memory

_REPO = pathlib.Path(__file__).parents[3]
_MESSAGES = _REPO / "data" / "mailbox" / "messages.jsonl"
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
def messages(fixture: dict[str, Any]) -> dict[str, mail.Message]:
    wanted = {
        span["message_id"]
        for claim in fixture["claims"]
        for span in claim["sources"]
    } | {TRIGGER}
    found = {raw["id"]: _message(raw) for raw in fixture["messages"]}
    for line in _MESSAGES.read_text("utf-8").splitlines():
        raw = json.loads(line)
        if raw["id"] in wanted:
            found[raw["id"]] = _message(raw)
    return found


@pytest.fixture(scope="module")
def claims(fixture: dict[str, Any]) -> list[memory.Claim]:
    return [memory.Claim.model_validate(raw) for raw in fixture["claims"]]


@pytest.fixture(scope="module")
def aliases(fixture: dict[str, Any]) -> list[memory.Alias]:
    return [memory.Alias.model_validate(raw) for raw in fixture["aliases"]]


def _keys_at(
    trigger: mail.Message,
    claims: list[memory.Claim],
    aliases: list[memory.Alias],
    cutoff: str,
) -> memory.Keys:
    known = memory.vocabulary(claims, aliases, cutoff)
    return memory.trigger_keys(trigger, known)


def _slice(
    keys: memory.Keys,
    claims: list[memory.Claim],
    aliases: list[memory.Alias],
    *,
    cutoff: str = CUTOFF,
    allowance: int = ROOMY,
) -> memory.Slice:
    return memory.select_slice(
        memory.SliceRequest(
            mailbox=MAILBOX,
            access_scopes=SCOPES,
            cutoff=cutoff,
            keys=keys,
            allowance_tokens=allowance,
            compiler_version=VERSION,
        ),
        claims,
        aliases,
    )


def _ids(found: memory.Slice) -> list[str]:
    return [entry.claim.claim_id for entry in found.entries]


# --- Canonical forms ------------------------------------------------------


def test_two_spellings_of_one_contract_id_are_one_key():
    assert memory.canonical_reference("1250-08") == "125008"
    assert memory.canonical_reference("r-420-01") == "R42001"
    assert memory.Keys(contract_ids=("1250-08", "125008")).contract_ids == (
        "125008",
    )


def test_names_and_addresses_are_stored_in_one_form():
    keys = memory.Keys(
        addresses=(" Chris.Germany@Enron.com ",),
        organizations=("Boston Gas, Inc.", "boston  gas inc"),
    )

    assert keys.addresses == ("chris.germany@enron.com",)
    assert keys.organizations == ("boston gas inc",)


def test_one_figure_in_two_gas_units_is_the_same_figure():
    mdq = memory.Quantity(value="35,465", unit="MDQ")
    dth = memory.Quantity(value="35465.0", unit="dth")

    assert mdq.value == dth.value == "35465"
    assert mdq.same_figure(dth)
    assert not mdq.same_figure(memory.Quantity(value="35,679", unit="dth"))
    assert not mdq.same_figure(memory.Quantity(value="35,465", unit="$"))
    assert mdq.same_figure(memory.Quantity(value="35465"))


def test_keys_are_read_from_text_by_pattern():
    keys = memory.keys_from_text(
        "release back to Boston Gas the 35,679 Dth/d beginning July 1, "
        "through 4/1/07. Contract 125008, MDQ 35,465, deal 1250-08, "
        "Boston Gas R-420-01, about $1,200.50. Call 203-925-7274 in 2002."
    )

    assert keys.quantities == (
        memory.Quantity(value="35679", unit="dth/d"),
        memory.Quantity(value="35465", unit="mdq"),
        memory.Quantity(value="1200.5", unit="usd"),
    )
    assert keys.reference_numbers == ("125008", "R42001")


# --- The fixture itself ---------------------------------------------------


def test_every_fixture_span_is_the_text_it_quotes(
    claims: list[memory.Claim], messages: dict[str, mail.Message]
):
    for claim in claims:
        assert claim.sources
        for span in claim.sources:
            text = getattr(messages[span.message_id], span.field)
            assert text[span.start : span.end] == span.quote
        newest = max(messages[s.message_id].sent_at for s in claim.sources)
        assert claim.observed_at == newest


def test_fixture_labels_and_kinds_are_the_known_ones(
    claims: list[memory.Claim],
):
    assert {claim.kind for claim in claims} == set(memory.ClaimKind)
    assert {claim.label for claim in claims} <= set(briefs.Label)


# --- A1 and E1: one trigger, one slice ------------------------------------


def test_the_shared_trigger_reaches_both_amounts_and_the_hidden_request(
    claims: list[memory.Claim],
    aliases: list[memory.Alias],
    messages: dict[str, mail.Message],
):
    keys = _keys_at(messages[TRIGGER], claims, aliases, CUTOFF)
    found = _slice(keys, claims, aliases)

    assert memory.Quantity(value="35679", unit="dth/d") in keys.quantities
    assert _ids(found) == [
        "c-e1-nom",
        "c-e1-ask",
        "c-a1-commitment",
        "c-a1-request",
        "c-fx-keyspan",
        "c-e1-term",
    ]
    routes = {entry.claim.claim_id: entry.routes for entry in found.entries}
    assert memory.Route.QUANTITY in routes["c-e1-nom"]
    # 35,465 is not the trigger's amount. These are found by other routes.
    for other_amount in ("c-e1-term", "c-e1-ask", "c-a1-request"):
        assert memory.Route.QUANTITY not in routes[other_amount]


def test_the_slice_does_not_depend_on_the_goal():
    assert "goal" not in memory.SliceRequest.model_fields


def test_the_same_request_gives_the_same_slice(
    claims: list[memory.Claim],
    aliases: list[memory.Alias],
    messages: dict[str, mail.Message],
):
    keys = _keys_at(messages[TRIGGER], claims, aliases, CUTOFF)

    first = _slice(keys, claims, aliases)
    second = _slice(keys, list(reversed(claims)), list(reversed(aliases)))

    assert first == second
    assert first.digest == second.digest


# --- No single identifier is required -------------------------------------

_KEY_FIELDS = sorted(memory.Keys.model_fields)


@pytest.mark.parametrize("dropped", _KEY_FIELDS)
def test_dropping_one_kind_of_key_loses_no_claim_with_another_route(
    dropped: str,
    claims: list[memory.Claim],
    aliases: list[memory.Alias],
    messages: dict[str, mail.Message],
):
    keys = _keys_at(messages[TRIGGER], claims, aliases, CUTOFF)
    full = _slice(keys, claims, aliases)
    by_two_or_more = {
        entry.claim.claim_id for entry in full.entries if len(entry.routes) >= 2
    }
    assert by_two_or_more

    without = _slice(keys.model_copy(update={dropped: ()}), claims, aliases)

    assert by_two_or_more <= set(_ids(without))


def test_a_trigger_with_no_amount_still_finds_both_amounts(
    claims: list[memory.Claim],
    aliases: list[memory.Alias],
    messages: dict[str, mail.Message],
):
    keys = _keys_at(messages[TRIGGER], claims, aliases, CUTOFF)

    found = _slice(keys.model_copy(update={"quantities": ()}), claims, aliases)

    assert {"c-e1-nom", "c-e1-term"} <= set(_ids(found))


@pytest.mark.parametrize(
    ("keys", "expected"),
    [
        (memory.Keys(thread_ids=("t-fx-inv",)), "c-fx-cancel"),
        (memory.Keys(addresses=("jmorgan@keyspanenergy.com",)), "c-a1-request"),
        (memory.Keys(people=("Liz Danehy",)), "c-a1-request"),
        (memory.Keys(organizations=("Calpine",)), "c-fx-vol-2"),
        (memory.Keys(reference_numbers=("1250-08",)), "c-e1-nom"),
        (memory.Keys(reference_numbers=("77120",)), "c-fx-cancel"),
        (
            memory.Keys(
                quantities=(memory.Quantity(value="7500", unit="dth"),)
            ),
            "c-fx-vol-2",
        ),
    ],
)
def test_each_route_is_enough_on_its_own(
    keys: memory.Keys,
    expected: str,
    claims: list[memory.Claim],
    aliases: list[memory.Alias],
):
    found = _slice(keys, claims, aliases)

    assert expected in _ids(found)
    assert all(len(entry.routes) == 1 for entry in found.entries)


def test_no_shared_key_means_no_claim(
    claims: list[memory.Claim], aliases: list[memory.Alias]
):
    found = _slice(memory.Keys(people=("nobody known",)), claims, aliases)

    assert found.entries == ()
    assert found.matched_ids == ()


# --- Eligibility: mailbox, scope and a strict cutoff ----------------------


def test_a_claim_observed_at_the_cutoff_is_not_visible(
    claims: list[memory.Claim], aliases: list[memory.Alias]
):
    keys = memory.Keys(reference_numbers=("451022",))

    at = _slice(keys, claims, aliases, cutoff="2001-05-10T10:00:00Z")
    after = _slice(keys, claims, aliases, cutoff="2001-05-10T10:00:01Z")

    assert _ids(at) == ["c-fx-vol-1"]
    assert _ids(after) == ["c-fx-vol-2"]


def test_another_mailbox_or_scope_sees_nothing(
    claims: list[memory.Claim], aliases: list[memory.Alias]
):
    keys = memory.Keys(organizations=("Iroquois",))

    def ask(mailbox: str, scopes: tuple[str, ...]) -> memory.Slice:
        return memory.select_slice(
            memory.SliceRequest(
                mailbox=mailbox,
                access_scopes=scopes,
                cutoff=CUTOFF,
                keys=keys,
                allowance_tokens=ROOMY,
                compiler_version=VERSION,
            ),
            claims,
            aliases,
        )

    assert ask(MAILBOX, SCOPES).entries
    assert ask("mann-k", SCOPES).entries == ()
    assert ask(MAILBOX, ("legal",)).entries == ()


def test_another_compiler_version_is_another_memory(
    claims: list[memory.Claim], aliases: list[memory.Alias]
):
    request = memory.SliceRequest(
        mailbox=MAILBOX,
        access_scopes=SCOPES,
        cutoff=CUTOFF,
        keys=memory.Keys(organizations=("Iroquois",)),
        allowance_tokens=ROOMY,
        compiler_version="fixture-2",
    )

    assert memory.select_slice(request, claims, aliases).entries == ()


def test_what_is_on_nearly_every_mail_links_nothing(
    claims: list[memory.Claim], aliases: list[memory.Alias]
):
    keys = memory.Keys(
        addresses=("chris.germany@enron.com",), people=("Chris Germany",)
    )

    def ask(ignored: memory.Keys) -> memory.Slice:
        return memory.select_slice(
            memory.SliceRequest(
                mailbox=MAILBOX,
                access_scopes=SCOPES,
                cutoff=CUTOFF,
                keys=keys,
                allowance_tokens=ROOMY,
                compiler_version=VERSION,
                ignored=ignored,
            ),
            claims,
            aliases,
        )

    assert len(ask(memory.Keys()).entries) >= 5
    assert ask(keys).entries == ()


def test_a_source_hash_changes_with_any_part_of_the_message(
    messages: dict[str, mail.Message],
):
    message = messages[TRIGGER]
    edited = message.model_copy(update={"body": message.body + " "})

    assert memory.source_hash(message) == memory.source_hash(message)
    assert memory.source_hash(message) != memory.source_hash(edited)
    assert len(memory.source_hash(message)) == 64


# --- Applicability: changes, cancellations, validity ----------------------


def test_a_changed_amount_replaces_the_old_one_and_keeps_it_on_record(
    claims: list[memory.Claim], aliases: list[memory.Alias]
):
    keys = memory.Keys(reference_numbers=("451022",))
    later = "2001-05-20T10:00:00Z"

    status = memory.statuses(
        claims, mailbox=MAILBOX, access_scopes=SCOPES, cutoff=later
    )

    assert _ids(_slice(keys, claims, aliases, cutoff=later)) == ["c-fx-vol-2"]
    assert status["c-fx-vol-1"] is memory.ClaimStatus.SUPERSEDED
    assert status["c-fx-vol-2"] is memory.ClaimStatus.ACTIVE


def test_a_cancellation_removes_the_commitment_only_once_it_is_known(
    claims: list[memory.Claim], aliases: list[memory.Alias]
):
    keys = memory.Keys(reference_numbers=("77120",))

    before = _slice(keys, claims, aliases, cutoff="2001-07-02T00:00:00Z")
    after = _slice(keys, claims, aliases, cutoff="2001-07-04T00:00:00Z")
    status = memory.statuses(
        claims,
        mailbox=MAILBOX,
        access_scopes=SCOPES,
        cutoff="2001-07-04T00:00:00Z",
    )

    assert _ids(before) == ["c-fx-commit"]
    assert _ids(after) == ["c-fx-cancel"]
    assert status["c-fx-commit"] is memory.ClaimStatus.CANCELLED


def test_a_claim_past_its_validity_is_not_current(
    claims: list[memory.Claim], aliases: list[memory.Alias]
):
    keys = memory.Keys(organizations=("Transco",))

    during = _slice(keys, claims, aliases, cutoff="2001-02-01T00:00:00Z")
    after = _slice(keys, claims, aliases, cutoff="2001-04-01T00:00:00Z")

    assert _ids(during) == ["c-fx-expired"]
    assert after.entries == ()


def test_a_claim_about_the_future_is_already_known(
    claims: list[memory.Claim], aliases: list[memory.Alias]
):
    appointment = claims[0].model_copy(
        update={
            "claim_id": "c-future",
            "valid_from": "2003-01-01T00:00:00Z",
            "valid_to": "2003-01-02T00:00:00Z",
        }
    )

    found = _slice(
        memory.Keys(people=("Liz Danehy",)), [*claims, appointment], aliases
    )

    assert "c-future" in _ids(found)


def test_conflicting_amounts_for_one_contract_both_stay_visible(
    claims: list[memory.Claim], aliases: list[memory.Alias]
):
    found = _slice(memory.Keys(contract_ids=("125008",)), claims, aliases)

    amounts = {
        quantity.value
        for entry in found.entries
        for quantity in entry.claim.keys.quantities
    }
    assert _ids(found) == ["c-e1-term", "c-e1-nom"]
    assert amounts == {"35465", "35679"}


# --- Aliases are learned, and only count once learned ---------------------


def test_an_alias_links_two_names_only_after_the_mail_that_gives_it(
    claims: list[memory.Claim], aliases: list[memory.Alias]
):
    keys = memory.Keys(organizations=("Boston Gas",))

    before = _slice(keys, claims, aliases, cutoff="2002-03-20T00:00:00Z")
    after = _slice(keys, claims, aliases, cutoff="2002-04-01T00:00:00Z")

    assert "c-fx-keyspan" not in _ids(before)
    assert "c-fx-keyspan" in _ids(after)


def test_trigger_names_come_only_from_what_was_known_at_the_cutoff(
    claims: list[memory.Claim],
    aliases: list[memory.Alias],
    messages: dict[str, mail.Message],
):
    early = _keys_at(messages[TRIGGER], claims, aliases, "2002-01-01T00:00:00Z")
    late = _keys_at(messages[TRIGGER], claims, aliases, CUTOFF)

    assert early.organizations == ()
    assert set(late.organizations) == {"boston gas", "iroquois", "keyspan"}
    assert late.people == ("robin zaleski",)
    assert late.reference_numbers == ("R42001",)


# --- Order, allowance, and later mail -------------------------------------


def test_order_is_routes_then_newest_then_id(
    claims: list[memory.Claim], aliases: list[memory.Alias]
):
    base = claims[0]

    def twin(name: str, observed_at: str) -> memory.Claim:
        # Its own words: claims that say the same thing in the same
        # words are one claim to the slice (see the repeat tests).
        return base.model_copy(
            update={
                "claim_id": name,
                "observed_at": observed_at,
                "text": f"{base.text} Noted as {name}.",
            }
        )

    pool = [
        twin("c-b", "2002-03-01T00:00:00Z"),
        twin("c-a", "2002-03-01T00:00:00Z"),
        twin("c-new", "2002-04-01T00:00:00Z"),
    ]
    one_route = memory.Keys(people=("Liz Danehy",))
    two_routes = memory.Keys(
        people=("Liz Danehy",), addresses=("jmorgan@keyspanenergy.com",)
    )

    assert _ids(_slice(one_route, pool, aliases)) == ["c-new", "c-a", "c-b"]
    assert _ids(_slice(two_routes, pool, aliases)) == ["c-new", "c-a", "c-b"]

    weaker = twin("c-newest-one-route", "2002-05-01T00:00:00Z").model_copy(
        update={"keys": memory.Keys(people=("Liz Danehy",))}
    )
    mixed = _slice(two_routes, [*pool, weaker], aliases)
    assert _ids(mixed) == ["c-new", "c-a", "c-b", "c-newest-one-route"]


def test_the_allowance_keeps_the_front_of_the_order(
    claims: list[memory.Claim],
    aliases: list[memory.Alias],
    messages: dict[str, mail.Message],
):
    keys = _keys_at(messages[TRIGGER], claims, aliases, CUTOFF)
    full = _slice(keys, claims, aliases)
    two = full.entries[0].tokens + full.entries[1].tokens

    exact = _slice(keys, claims, aliases, allowance=two)
    short = _slice(keys, claims, aliases, allowance=two - 1)
    none = _slice(keys, claims, aliases, allowance=0)

    assert _ids(exact) == _ids(full)[:2]
    assert exact.tokens == two
    assert _ids(short) == _ids(full)[:1]
    assert none.entries == ()
    assert exact.matched_ids == full.matched_ids


def test_mail_that_arrives_later_changes_nothing_about_an_earlier_slice(
    claims: list[memory.Claim],
    aliases: list[memory.Alias],
    messages: dict[str, mail.Message],
):
    trigger = messages[TRIGGER]
    before = _slice(_keys_at(trigger, claims, aliases, CUTOFF), claims, aliases)

    later_claim = claims[3].model_copy(
        update={
            "claim_id": "c-later",
            "observed_at": "2002-06-26T00:00:00Z",
            "supersedes": ("c-e1-nom",),
            "keys": claims[3].keys.model_copy(
                update={"organizations": ("Brand New Pipeline",)}
            ),
        }
    )
    later_alias = memory.Alias(
        route=memory.Route.ORGANIZATION,
        alias="Iroquois",
        canonical="Calpine",
        observed_at="2002-06-26T00:00:00Z",
        message_id="m-later",
    )
    grown_claims = [*claims, later_claim]
    grown_aliases = [*aliases, later_alias]
    after = _slice(
        _keys_at(trigger, grown_claims, grown_aliases, CUTOFF),
        grown_claims,
        grown_aliases,
    )

    assert after == before
    assert after.source_ids == before.source_ids


def test_a_slice_names_its_sources_and_its_size(
    claims: list[memory.Claim], aliases: list[memory.Alias]
):
    found = _slice(memory.Keys(contract_ids=("125008",)), claims, aliases)

    assert found.source_ids == ("m-42b72cf6df", "m-0c36349fa2")
    assert found.tokens == sum(entry.tokens for entry in found.entries)
    assert "m-42b72cf6df" in found.entries[0].text
    assert "known since 2002-02-06" in found.entries[0].text


def test_a_claim_id_is_stable_and_tells_facts_apart():
    def make(text: str, sources: list[str]) -> str:
        return memory.claim_id(
            mailbox=MAILBOX,
            kind=memory.ClaimKind.STATE,
            text=text,
            source_ids=sources,
            compiler_version=VERSION,
        )

    first = make("MDQ is 35,465.", ["m-b", "m-a"])

    # Case, white space and the order of the sources do not matter.
    assert first == make("mdq  is\n35,465.", ["m-a", "m-b"])
    assert first != make("MDQ is 35,679.", ["m-a", "m-b"])
    assert first.startswith("c-")


def test_a_sign_or_a_separator_makes_another_claim_id():
    # CP2 review: ids were made from the sentence without its signs, so
    # "$100" and "-$100" from one mail were one claim, and one was lost.
    def make(text: str, version: str = VERSION) -> str:
        return memory.claim_id(
            mailbox=MAILBOX,
            kind=memory.ClaimKind.STATE,
            text=text,
            source_ids=["m-a"],
            compiler_version=version,
        )

    assert make("The adjustment is $100.") != make("The adjustment is -$100.")
    assert make("The rate is 1.5.") != make("The rate is 15.")
    assert make("MDQ is 35,465.") != make("MDQ is 35 465")
    assert memory.canonical_text(" The  Adjustment is\t-$100. ") == (
        "the adjustment is -$100."
    )


def test_ids_of_the_earlier_compiler_versions_are_made_as_they_were():
    # What was stored under those versions must keep checking against
    # its content, so their rule stays, with its fault.
    def make(text: str) -> str:
        return memory.claim_id(
            mailbox=MAILBOX,
            kind=memory.ClaimKind.STATE,
            text=text,
            source_ids=["m-a"],
            compiler_version="gemma-claims-4",
        )

    assert make("The adjustment is $100.") == make("the adjustment is -$100")


# --- Repeats --------------------------------------------------------------


def _repeat(base: memory.Claim, name: str, **changes: object) -> memory.Claim:
    return base.model_copy(update={"claim_id": name, **changes})


def test_a_claim_in_the_same_words_is_left_out_as_a_repeat(
    claims: list[memory.Claim], aliases: list[memory.Alias]
):
    base = claims[0]
    resent = _repeat(
        base,
        "c-resent",
        observed_at="2002-04-02T09:00:00Z",
        text=f"  {base.text.upper()} ",
    )
    keys = memory.Keys(people=("Liz Danehy",))

    found = _slice(keys, [base, resent], aliases)

    # The newer one comes first in the order, so it is the one kept.
    assert _ids(found) == ["c-resent"]
    assert found.matched_ids == ("c-resent", base.claim_id)
    assert found.duplicate_ids == (base.claim_id,)


def test_a_repeat_spends_no_allowance(
    claims: list[memory.Claim], aliases: list[memory.Alias]
):
    base = claims[0]
    other = _repeat(
        base,
        "c-other",
        observed_at="2002-01-02T09:00:00Z",
        text="Liz Danehy is the bidder contact on the older contract.",
    )
    pool = [
        base,
        _repeat(base, "c-resent", observed_at="2002-04-02T09:00:00Z"),
        other,
    ]
    keys = memory.Keys(people=("Liz Danehy",))
    room = sum(_slice(keys, [one], aliases).tokens for one in (base, other))

    found = _slice(keys, pool, aliases, allowance=room)

    # Without the rule the repeat would take the place of the third.
    assert _ids(found) == ["c-resent", "c-other"]
    assert found.tokens == room


def test_the_same_words_for_another_period_or_kind_are_not_a_repeat(
    claims: list[memory.Claim], aliases: list[memory.Alias]
):
    base = claims[0]
    july = _repeat(
        base, "c-july", valid_from="2002-07-01", valid_to="2002-07-31"
    )
    august = _repeat(
        base, "c-august", valid_from="2002-08-01", valid_to="2002-08-31"
    )
    decided = _repeat(base, "c-decided", kind=memory.ClaimKind.DECISION)
    keys = memory.Keys(people=("Liz Danehy",))

    found = _slice(keys, [base, july, august, decided], aliases)

    assert sorted(_ids(found)) == sorted(
        [base.claim_id, "c-july", "c-august", "c-decided"]
    )
    assert found.duplicate_ids == ()


def test_two_amounts_that_differ_in_their_sign_both_stay_in_either_order(
    claims: list[memory.Claim], aliases: list[memory.Alias]
):
    # CP2 review: the repeat rule compared sentences without their
    # signs. Of "$100" and "-$100" from two mails only the newer one
    # reached the slice, and which one that was depended on arrival.
    base = claims[0]
    keys = memory.Keys(people=("Liz Danehy",))

    def pair(plus_at: str, minus_at: str) -> list[memory.Claim]:
        return [
            _repeat(
                base,
                "c-plus",
                text="The adjustment for Liz Danehy is $100.",
                observed_at=plus_at,
            ),
            _repeat(
                base,
                "c-minus",
                text="The adjustment for Liz Danehy is -$100.",
                observed_at=minus_at,
            ),
        ]

    plus_first = _slice(
        keys, pair("2002-03-01T09:00:00Z", "2002-03-02T09:00:00Z"), aliases
    )
    minus_first = _slice(
        keys, pair("2002-03-02T09:00:00Z", "2002-03-01T09:00:00Z"), aliases
    )

    assert _ids(plus_first) == ["c-minus", "c-plus"]
    assert _ids(minus_first) == ["c-plus", "c-minus"]
    for found in (plus_first, minus_first):
        assert found.duplicate_ids == ()
        assert "-$100" in " ".join(entry.text for entry in found.entries)
        assert " $100" in " ".join(entry.text for entry in found.entries)


@pytest.mark.parametrize(
    ("one", "other"),
    [
        ("The rate is 1.5 percent.", "The rate is 15 percent."),
        ("The volume is 35,465 Dth.", "The volume is 35.465 Dth."),
        ("The fee is (100).", "The fee is 100."),
        ("Pay more than 5.", "Pay more than -5."),
    ],
)
def test_sentences_that_differ_in_a_sign_or_separator_are_not_repeats(
    claims: list[memory.Claim],
    aliases: list[memory.Alias],
    one: str,
    other: str,
):
    base = claims[0]
    pool = [
        _repeat(base, "c-one", text=f"For Liz Danehy: {one}"),
        _repeat(base, "c-other", text=f"For Liz Danehy: {other}"),
    ]

    found = _slice(memory.Keys(people=("Liz Danehy",)), pool, aliases)

    assert sorted(_ids(found)) == ["c-one", "c-other"]
    assert found.duplicate_ids == ()


def test_the_exact_sentence_with_its_sign_is_still_a_repeat(
    claims: list[memory.Claim], aliases: list[memory.Alias]
):
    base = claims[0]
    pool = [
        _repeat(
            base,
            "c-first",
            text="The adjustment for Liz Danehy is -$100.",
            observed_at="2002-03-01T09:00:00Z",
        ),
        _repeat(
            base,
            "c-resent",
            text="the adjustment for  Liz Danehy is -$100.",
            observed_at="2002-03-02T09:00:00Z",
        ),
    ]

    found = _slice(memory.Keys(people=("Liz Danehy",)), pool, aliases)

    assert _ids(found) == ["c-resent"]
    assert found.duplicate_ids == ("c-first",)


def test_two_wordings_of_one_fact_both_stay(
    claims: list[memory.Claim], aliases: list[memory.Alias]
):
    base = claims[0]
    reworded = _repeat(
        base, "c-reworded", text="Joan Morgan wants to be the bidder contact."
    )

    found = _slice(
        memory.Keys(people=("Liz Danehy",)), [base, reworded], aliases
    )

    assert len(found.entries) == 2


def test_a_repeat_of_a_claim_that_no_longer_holds_is_not_hidden_by_it(
    claims: list[memory.Claim], aliases: list[memory.Alias]
):
    # The older claim was replaced. A later mail says the old words
    # again: that later claim holds, and nothing hides it.
    by_id = {claim.claim_id: claim for claim in claims}
    old = by_id["c-fx-vol-1"]
    again = _repeat(old, "c-fx-vol-again", observed_at="2001-06-01T10:00:00Z")
    keys = memory.Keys(reference_numbers=("451022",))

    found = _slice(keys, [*claims, again], aliases)

    assert _ids(found) == ["c-fx-vol-again", "c-fx-vol-2"]
    assert "c-fx-vol-1" not in found.matched_ids
    assert found.duplicate_ids == ()


def test_matching_keeps_the_repeat_the_slice_leaves_out(
    claims: list[memory.Claim], aliases: list[memory.Alias]
):
    base = claims[0]
    resent = _repeat(base, "c-resent", observed_at="2002-04-02T09:00:00Z")
    request = memory.SliceRequest(
        mailbox=MAILBOX,
        access_scopes=SCOPES,
        cutoff=CUTOFF,
        keys=memory.Keys(people=("Liz Danehy",)),
        allowance_tokens=0,
        compiler_version=VERSION,
    )

    matched = memory.matching(request, [base, resent], aliases)
    found = memory.select_slice(request, [base, resent], aliases)

    # No allowance and a repeat: the slice is empty, the match list whole.
    assert [claim.claim_id for claim, _ in matched] == [
        "c-resent",
        base.claim_id,
    ]
    assert found.matched_ids == ("c-resent", base.claim_id)
    assert found.entries == ()


# --- What a slice holds of one mail ----------------------------------------


def _from_mail(
    base: memory.Claim, name: str, message_id: str, **changes: object
) -> memory.Claim:
    source = base.sources[0].model_copy(update={"message_id": message_id})
    return _repeat(base, name, sources=(source,), **changes)


def test_the_fate_of_a_mails_claims_in_a_slice(
    claims: list[memory.Claim], aliases: list[memory.Alias]
):
    # CP2 review: "a claim from the needed mail is in the slice" hid two
    # different losses. A claim that matched and found no room is lost
    # by selection. A mail with no claim is lost by extraction.
    base = claims[0]
    newest = _from_mail(
        base, "c-newest", "m-new", observed_at="2002-04-03T09:00:00Z"
    )
    resent = _from_mail(
        base, "c-resent", "m-resent", observed_at="2002-04-02T09:00:00Z"
    )
    older = _from_mail(
        base,
        "c-older",
        "m-old",
        observed_at="2002-01-02T09:00:00Z",
        text="Liz Danehy is the bidder contact on the older contract.",
    )
    elsewhere = _from_mail(
        base,
        "c-elsewhere",
        "m-else",
        text="Somebody asked for the fuel rate.",
        keys=memory.Keys(people=("Nobody Known",)),
    )
    pool = [newest, resent, older, elsewhere]
    keys = memory.Keys(people=("Liz Danehy",))
    room = _slice(keys, [newest], aliases).tokens

    found = _slice(keys, pool, aliases, allowance=room)

    status = dict.fromkeys(
        (claim.claim_id for claim in pool), memory.ClaimStatus.ACTIVE
    )

    def fate(slice_: memory.Slice, *ids: str) -> tuple[memory.Fate, int | None]:
        return memory.fate(slice_, pool, ids, status)

    assert _ids(found) == ["c-newest"]
    assert fate(found, "m-new") == (memory.Fate.IN_SLICE, 1)
    assert fate(found, "m-resent") == (memory.Fate.REPEAT, 2)
    assert fate(found, "m-old") == (memory.Fate.CUT, 3)
    assert fate(found, "m-else") == (memory.Fate.NOT_MATCHED, None)
    assert fate(found, "m-none") == (memory.Fate.NO_CLAIM, None)
    # Any mail of a group will do, and the best outcome counts.
    assert fate(found, "m-old", "m-new") == (memory.Fate.IN_SLICE, 1)
    # With room for all, the older claim is in.
    roomy = _slice(keys, pool, aliases)
    assert fate(roomy, "m-old")[0] is memory.Fate.IN_SLICE


def _fate_at(
    pool: list[memory.Claim],
    aliases: list[memory.Alias],
    keys: memory.Keys,
    *ids: str,
) -> memory.Fate:
    found = _slice(keys, pool, aliases)
    status = memory.statuses(
        pool, mailbox=MAILBOX, access_scopes=SCOPES, cutoff=CUTOFF
    )
    return memory.fate(found, pool, ids, status)[0]


def test_a_claim_that_no_longer_holds_is_not_called_a_missed_match(
    claims: list[memory.Claim], aliases: list[memory.Alias]
):
    # CP2 revalidation: a claim that was replaced or had run out before
    # the cutoff was reported as "not matched by the trigger's keys".
    # It never came to matching. Calling it a miss of the keys points
    # the improvement work at the wrong part.
    base = claims[0]
    keys = memory.Keys(people=("Liz Danehy",))
    approval = _from_mail(
        base, "c-approval", "m-yes", observed_at="2002-01-02T09:00:00Z"
    )
    refusal = _from_mail(
        base,
        "c-refusal",
        "m-no",
        observed_at="2002-01-05T09:00:00Z",
        supersedes=("c-approval",),
    )
    withdrawn = _from_mail(
        base, "c-withdrawn", "m-asked", observed_at="2002-01-02T09:00:00Z"
    )
    withdrawal = _from_mail(
        base,
        "c-withdrawal",
        "m-stop",
        observed_at="2002-01-06T09:00:00Z",
        text="The request is withdrawn.",
        cancels=("c-withdrawn",),
    )
    run_out = _from_mail(
        base,
        "c-run-out",
        "m-term",
        observed_at="2002-01-02T09:00:00Z",
        text="Liz Danehy is the bidder contact until the end of January.",
        valid_to="2002-01-31T23:59:59Z",
    )
    elsewhere = _from_mail(
        base,
        "c-elsewhere",
        "m-else",
        text="Somebody asked for the fuel rate.",
        keys=memory.Keys(people=("Nobody Known",)),
    )
    pool = [approval, refusal, withdrawn, withdrawal, run_out, elsewhere]

    def fate(*ids: str) -> memory.Fate:
        return _fate_at(pool, aliases, keys, *ids)

    assert fate("m-no") is memory.Fate.IN_SLICE
    assert fate("m-yes") is memory.Fate.SUPERSEDED
    assert fate("m-asked") is memory.Fate.CANCELLED
    assert fate("m-term") is memory.Fate.EXPIRED
    # This one holds, and no key of the trigger finds it.
    assert fate("m-else") is memory.Fate.NOT_MATCHED
    assert fate("m-none") is memory.Fate.NO_CLAIM
    # The best outcome counts: a claim that holds comes before one that
    # does not, and a claim in the slice before both.
    assert fate("m-term", "m-else") is memory.Fate.NOT_MATCHED
    assert fate("m-term", "m-yes") is memory.Fate.SUPERSEDED
    assert fate("m-term", "m-no") is memory.Fate.IN_SLICE
    # The keys would have found each of them: with the link or the end
    # date gone, the same claim is in the slice.
    assert _fate_at([approval], aliases, keys, "m-yes") is memory.Fate.IN_SLICE
    lasting = run_out.model_copy(update={"valid_to": None})
    assert _fate_at([*pool[:4], lasting], aliases, keys, "m-term") is (
        memory.Fate.IN_SLICE
    )
    # A claim observed from the cutoff on does not exist yet.
    late = _from_mail(base, "c-late", "m-late", observed_at=CUTOFF)
    assert _fate_at([*pool, late], aliases, keys, "m-late") is (
        memory.Fate.NO_CLAIM
    )
