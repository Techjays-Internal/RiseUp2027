import json
import pathlib
from typing import Any

import pytest

from utility_driven_rag_agent.gathering.application import extraction
from utility_driven_rag_agent.gathering.domain import briefs
from utility_driven_rag_agent.gathering.domain import mail
from utility_driven_rag_agent.gathering.domain import memory
from utility_driven_rag_agent.gathering.domain import pilot
from utility_driven_rag_agent.gathering.domain import spans
from utility_driven_rag_agent.gathering.infrastructure import jsonl_mailbox

_REPO = pathlib.Path(__file__).parents[3]
_MESSAGES = _REPO / "data" / "mailbox" / "messages.jsonl"
_REFERENCE = _REPO / "evals" / "pilot" / "reference.json"

MAILBOX = "germany-c"
SCOPE = "owner"
VERSION = "test-1"

DECISION = mail.Message(
    id="m-decision",
    thread_id="t-mcv",
    sent_at="2002-04-23T15:50:39Z",
    sender="ed@example.com",
    to=("chris@example.com",),
    cc=(),
    subject="RE: Midland Cogeneration",
    body="Chris,\nWe will supply MCV 1.  We will NOT supply MCV 2.\nEd",
    quoted="",
)
LATER = mail.Message(
    id="m-later",
    thread_id="t-mcv",
    sent_at="2002-05-20T14:11:14Z",
    sender="robin@example.com",
    to=("chris@example.com",),
    cc=(),
    subject="trunkline",
    body="mcv wants the gas back for tomorrow. MCV 2 is still not supplied.",
    quoted="",
)
MESSAGES = {DECISION.id: DECISION, LATER.id: LATER}

REFERENCE = pilot.Reference(
    version="ref-test",
    written_at="2026-12-17",
    written_by="test",
    owner_review="pending",
    about="",
    selection="",
    messages=[
        pilot.PilotMessage(
            id="m-decision",
            category="critical",
            facts=[
                pilot.ExpectedFact(
                    id="f-1",
                    kind=memory.ClaimKind.DECISION,
                    critical=True,
                    fact="Enron will supply MCV 1.",
                    field="body",
                    anchor="We will supply MCV 1.",
                    must_mention=[["MCV 1", "MCV I"]],
                ),
                pilot.ExpectedFact(
                    id="f-2",
                    kind=memory.ClaimKind.DECISION,
                    critical=True,
                    fact="Enron will not supply MCV 2.",
                    field="body",
                    anchor="We will NOT supply MCV 2.",
                    must_mention=[["MCV 2"], ["not", "refus"]],
                ),
            ],
        ),
        pilot.PilotMessage(id="m-later", category="ordinary", facts=[]),
    ],
)


def _claim(
    message: mail.Message,
    quote: str,
    text: str,
    *,
    kind: memory.ClaimKind = memory.ClaimKind.DECISION,
    **more: Any,
) -> memory.Claim:
    found = spans.find(message.body, quote)
    assert found is not None
    values: dict[str, Any] = {
        "claim_id": memory.claim_id(
            mailbox=MAILBOX,
            kind=kind,
            text=text,
            source_ids=[message.id],
            compiler_version=VERSION,
        ),
        "mailbox": MAILBOX,
        "access_scope": SCOPE,
        "kind": kind,
        "text": text,
        "label": briefs.Label.OBSERVED,
        "observed_at": message.sent_at,
        "sources": (
            memory.SourceSpan(
                message_id=message.id,
                field="body",
                start=found[0],
                end=found[1],
                quote=message.body[found[0] : found[1]],
            ),
        ),
        "keys": memory.Keys(thread_ids=(message.thread_id,)),
        "compiler_version": VERSION,
    }
    return memory.Claim.model_validate(values | more)


SUPPLY = _claim(DECISION, "We will supply MCV 1.", "Enron will supply MCV 1.")
REFUSE = _claim(
    DECISION, "We will NOT supply MCV 2.", "Enron refuses to supply MCV 2."
)


def _score(
    *claims: memory.Claim,
    supported: dict[str, bool] | None = None,
    failed: tuple[str, ...] = (),
) -> pilot.Score:
    by_message: dict[str, list[memory.Claim]] = {}
    for claim in claims:
        by_message.setdefault(claim.sources[0].message_id, []).append(claim)
    return pilot.score(
        REFERENCE,
        by_message,
        [],
        MESSAGES,
        compiler_version=VERSION,
        access_scopes=(SCOPE,),
        failed_messages=failed,
        supported=supported,
    )


def test_key_words_match_at_word_starts_in_any_case_with_or_without_commas():
    assert pilot.mentions("Ed REFUSED the 35465 dth", [["refus"], ["35,465"]])
    assert pilot.mentions("the 35,465 dth", [["35465"]])
    assert not pilot.mentions("the nomination", [["not"]])
    assert not pilot.mentions("unpaid", [["pay"]])
    assert pilot.mentions("anything", [])


def test_both_critical_facts_are_recovered_by_their_claims():
    found = _score(
        SUPPLY,
        REFUSE,
        supported={SUPPLY.claim_id: True, REFUSE.claim_id: True},
    )

    assert (found.critical_recovered, found.critical_total) == (2, 2)
    assert found.critical_recall == 1.0
    assert [fact.claim_id for fact in found.facts] == [
        SUPPLY.claim_id,
        REFUSE.claim_id,
    ]
    assert found.kinds_agree == 2


def test_one_claim_that_quotes_and_names_both_recovers_both():
    both = _claim(
        DECISION,
        "We will supply MCV 1.  We will NOT supply MCV 2.",
        "Enron will supply MCV 1 and will not supply MCV 2.",
    )

    found = _score(both)

    assert found.critical_recovered == 2


def test_a_claim_that_quotes_the_place_but_says_otherwise_recovers_nothing():
    wrong = _claim(
        DECISION, "We will NOT supply MCV 2.", "Enron will supply MCV 2."
    )

    found = _score(SUPPLY, wrong)

    assert found.critical_recovered == 1
    assert found.critical_recall == 0.5


def test_a_claim_that_says_it_but_quotes_elsewhere_recovers_nothing():
    elsewhere = _claim(DECISION, "Ed", "Enron refuses to supply MCV 2.")

    found = _score(elsewhere)

    assert found.critical_recovered == 0


def test_a_kind_that_differs_is_counted_but_does_not_block_recovery():
    as_state = _claim(
        DECISION,
        "We will supply MCV 1.",
        "Enron will supply MCV 1.",
        kind=memory.ClaimKind.STATE,
    )

    found = _score(as_state)

    assert found.facts[0].recovered
    assert found.kinds_agree == 0


def test_valid_claims_have_valid_references():
    found = _score(SUPPLY, REFUSE)

    assert found.references_valid == found.claims == 2
    assert found.invalid_claims == []
    assert found.references_share == 1.0


@pytest.mark.parametrize(
    ("change", "problem"),
    [
        ({"observed_at": "2002-04-24T00:00:00Z"}, "observed_at"),
        ({"claim_id": "c-000000000000"}, "claim_id"),
        ({"supersedes": ("c-missing",)}, "unknown claim"),
        (
            {
                "valid_from": "2002-06-01T00:00:00Z",
                "valid_to": "2002-05-01T00:00:00Z",
            },
            "validity",
        ),
    ],
)
def test_each_kind_of_broken_reference_is_caught(
    change: dict[str, Any], problem: str
):
    broken = SUPPLY.model_copy(update=change)

    found = _score(broken)

    assert found.references_valid == 0
    assert problem in " ".join(found.invalid_claims[0].problems)


def test_a_span_that_is_not_its_quote_is_caught():
    span = SUPPLY.sources[0]
    shifted = SUPPLY.model_copy(
        update={"sources": (span.model_copy(update={"start": span.start + 1}),)}
    )

    found = _score(shifted)

    assert "not its quote" in found.invalid_claims[0].problems[0]


def test_a_link_must_point_at_an_earlier_claim():
    newer = _claim(
        LATER, "MCV 2 is still not supplied.", "MCV 2 is still not supplied."
    )
    backwards = REFUSE.model_copy(update={"supersedes": (newer.claim_id,)})
    forwards = newer.model_copy(update={"supersedes": (REFUSE.claim_id,)})

    assert "not earlier" in " ".join(
        _score(backwards, newer).invalid_claims[0].problems
    )
    assert _score(REFUSE, forwards).invalid_claims == []


def test_no_leak_when_every_claim_is_older_than_the_view_that_holds_it():
    newer = _claim(
        LATER, "MCV 2 is still not supplied.", "MCV 2 is still not supplied."
    )

    assert _score(SUPPLY, REFUSE, newer).leaks == []


def test_a_claim_dated_before_the_mail_it_cites_is_a_leak():
    backdated = _claim(
        LATER, "MCV 2 is still not supplied.", "MCV 2 is still not supplied."
    ).model_copy(update={"observed_at": "2002-01-01T00:00:00Z"})

    found = _score(SUPPLY, backdated)

    assert any("sent after it" in leak for leak in found.leaks)
    assert any("slice at m-later" in leak for leak in found.leaks)
    assert not found.passed()


def test_the_pilot_passes_only_when_all_four_checks_hold():
    verdicts = {SUPPLY.claim_id: True, REFUSE.claim_id: True}

    assert _score(SUPPLY, REFUSE, supported=verdicts).passed()
    # Unjudged, half judged, a failed mail, or a missed fact: not passed.
    assert not _score(SUPPLY, REFUSE).passed()
    assert not _score(
        SUPPLY, REFUSE, supported={SUPPLY.claim_id: True}
    ).passed()
    assert not _score(
        SUPPLY, REFUSE, supported=verdicts, failed=("m-later",)
    ).passed()
    assert not _score(SUPPLY, supported={SUPPLY.claim_id: True}).passed()


def test_unsupported_claims_are_counted_and_named():
    found = _score(
        SUPPLY,
        REFUSE,
        supported={SUPPLY.claim_id: True, REFUSE.claim_id: False},
    )

    assert (found.supported, found.judged) == (1, 2)
    assert found.supported_share == 0.5
    assert found.unsupported_claims == [REFUSE.claim_id]
    assert not found.passed()


# --- Only a supported claim recovers a fact -------------------------------
#
# CP2 review: a claim that quoted the right place and held the right
# words recovered a fact even when the reader had judged it unsupported.


def test_a_claim_judged_unsupported_recovers_no_fact():
    found = _score(
        SUPPLY,
        REFUSE,
        supported={SUPPLY.claim_id: True, REFUSE.claim_id: False},
    )

    assert (found.critical_recovered, found.critical_total) == (1, 2)
    missed = found.facts[1]
    assert (missed.fact_id, missed.recovered) == ("f-2", False)
    assert missed.claim_id is None
    assert missed.unsupported_matches == [REFUSE.claim_id]
    assert found.critical_recall == 0.5
    assert not found.passed()


def test_another_supported_claim_may_recover_the_fact():
    again = _claim(
        DECISION, "We will NOT supply MCV 2.", "Enron will not supply MCV 2."
    )

    found = _score(
        SUPPLY,
        REFUSE,
        again,
        supported={
            SUPPLY.claim_id: True,
            REFUSE.claim_id: False,
            again.claim_id: True,
        },
    )

    assert (found.critical_recovered, found.critical_total) == (2, 2)
    assert found.facts[1].claim_id == again.claim_id
    assert found.facts[1].unsupported_matches == [REFUSE.claim_id]


def test_a_claim_nobody_judged_recovers_nothing_once_others_are_judged():
    found = _score(SUPPLY, REFUSE, supported={SUPPLY.claim_id: True})

    assert found.critical_recovered == 1
    assert found.facts[1].unsupported_matches == [REFUSE.claim_id]


def test_recall_before_any_verdict_is_provisional_and_never_a_pass():
    found = _score(SUPPLY, REFUSE)

    assert (found.critical_recovered, found.critical_total) == (2, 2)
    assert found.supported is None
    assert not found.passed()


def test_thresholds_are_the_ones_the_roadmap_names():
    assert pilot.CRITICAL_RECALL_REQUIRED == 0.80
    assert pilot.SUPPORTED_REQUIRED == 0.90
    assert pilot.REFERENCES_REQUIRED == 1.00
    assert pilot.LEAKS_ALLOWED == 0


# --- The reference set on disk ----------------------------------------------


@pytest.fixture(scope="module")
def reference() -> pilot.Reference:
    return pilot.Reference.model_validate_json(_REFERENCE.read_text("utf-8"))


@pytest.fixture(scope="module")
def mailbox(reference: pilot.Reference) -> dict[str, mail.Message]:
    wanted = {message.id for message in reference.messages}
    found: dict[str, mail.Message] = {}
    for line in _MESSAGES.read_text("utf-8").splitlines():
        raw = json.loads(line)
        if raw["id"] in wanted:
            found[raw["id"]] = mail.Message(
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
    return found


def test_the_reference_set_has_twenty_mails_in_four_equal_groups(
    reference: pilot.Reference,
):
    categories = [message.category for message in reference.messages]

    assert len({message.id for message in reference.messages}) == 20
    assert {name: categories.count(name) for name in set(categories)} == {
        "critical": 5,
        "changing": 5,
        "contradictory": 5,
        "ordinary": 5,
    }


def test_every_reference_anchor_is_in_its_mail(
    reference: pilot.Reference, mailbox: dict[str, mail.Message]
):
    assert pilot.reference_problems(reference, mailbox) == []


def test_the_reference_set_has_enough_critical_facts_to_measure(
    reference: pilot.Reference,
):
    critical = [
        fact
        for message in reference.messages
        for fact in message.facts
        if fact.critical
    ]

    assert len(critical) >= 15


# --- The reviewed attempt, scored again -----------------------------------
#
# The check Codex asked for on pilot attempt 4, whose saved score is
# 17 of 19 critical facts and 50 of 51 supported claims. The attempt's
# files are read and not written.

_ATTEMPT_4 = _REPO / "evals" / "pilot" / "attempts" / "20261217T172237Z"


def _attempt_4(
    reference: pilot.Reference, flipped: tuple[str, ...] = ()
) -> pilot.Score:
    """Scores attempt 4, with the claims of some facts judged unsupported."""
    compiled = [
        extraction.Compiled.model_validate_json(line)
        for line in (_ATTEMPT_4 / "compiled.jsonl")
        .read_text("utf-8")
        .splitlines()
        if line.strip()
    ]
    verdicts = json.loads((_ATTEMPT_4 / "supported.json").read_text("utf-8"))
    supported = {
        claim_id: bool(verdict["supported"])
        for claim_id, verdict in verdicts["claims"].items()
    }
    messages = {
        message.id: message
        for message in jsonl_mailbox.JsonlMailbox(_MESSAGES).all_messages()
    }

    def scored() -> pilot.Score:
        return pilot.score(
            reference,
            {one.message_id: one.claims for one in compiled},
            [alias for one in compiled for alias in one.aliases],
            messages,
            compiler_version=compiled[0].compiler_version,
            access_scopes=("owner",),
            failed_messages=[one.message_id for one in compiled if one.failed],
            supported=supported,
        )

    for fact in scored().facts:
        if fact.fact_id in flipped:
            assert fact.claim_id is not None
            supported[fact.claim_id] = False
    return scored()


def test_attempt_4_as_judged_keeps_its_17_of_19(reference: pilot.Reference):
    found = _attempt_4(reference)

    assert (found.critical_recovered, found.critical_total) == (17, 19)
    assert (found.supported, found.judged, found.claims) == (50, 51, 51)
    assert found.critical_recall >= pilot.CRITICAL_RECALL_REQUIRED
    # Every one of the 17 is recovered by a claim judged supported.
    assert not any(
        fact.unsupported_matches
        for fact in found.facts
        if fact.critical and fact.recovered and fact.claim_id is None
    )
    # The source check that is new since then finds the claim of this
    # attempt that was cited under the heading of another contract.
    assert [(one.claim_id, one.message_id) for one in found.invalid_claims] == [
        ("c-40d506114fbf", "m-0c36349fa2")
    ]
    assert "the claim names another" in found.invalid_claims[0].problems[0]


def test_two_unsupported_decisions_fail_the_pilot(reference: pilot.Reference):
    # The claims that recover p03-1 and p04-1, judged unsupported: as if
    # each had said the opposite of its mail.
    found = _attempt_4(reference, flipped=("p03-1", "p04-1"))

    assert (found.critical_recovered, found.critical_total) == (15, 19)
    assert (found.supported, found.judged) == (48, 51)
    assert found.critical_recall < pilot.CRITICAL_RECALL_REQUIRED
    assert found.supported_share is not None
    assert found.supported_share >= pilot.SUPPORTED_REQUIRED
    assert not found.passed()
    missed = {fact.fact_id for fact in found.facts if not fact.recovered}
    assert {"p03-1", "p04-1"} <= missed


# --- A stored place under the wrong sign, or inside a number ---------------
#
# CP2 revalidation: two claims that differ only in the sign of their
# amount were both cited at the first of two equal rows, because a name
# stood above it. And a claim was cited at part of a number.


def _rows(*amounts: str) -> mail.Message:
    body = "Hi Sam,\n" + "\n\n".join(
        f"{amount}\nPayment blocked" for amount in amounts
    )
    return DECISION.model_copy(update={"id": "m-rows", "body": body})


def _proposed(text: str, quote: str = "Payment blocked") -> Any:
    return extraction.RawClaim.model_validate(
        {
            "kind": "state",
            "text": text,
            "quote": quote,
            "label": "stated",
            "people": ["Sam"],
            "organizations": [],
            "projects": [],
            "contract_ids": [],
            "valid_from": "",
            "valid_to": "",
            "change": "none",
        }
    )


def _extracted(message: mail.Message, *claims: Any):
    return extraction.check(
        message,
        extraction.RawExtraction(claims=list(claims), aliases=[]),
        field=extraction.BODY,
        mailbox=MAILBOX,
        access_scope=SCOPE,
    )


@pytest.mark.parametrize(
    ("amounts", "plus", "minus"),
    [
        (("-$100", "$100"), (36, 51), (14, 29)),
        (("$100", "-$100"), (13, 28), (36, 51)),
    ],
)
def test_opposite_amounts_are_each_cited_at_their_own_row(
    amounts: tuple[str, str], plus: tuple[int, int], minus: tuple[int, int]
):
    message = _rows(*amounts)
    messages = {message.id: message}

    drafts, _, rejected = _extracted(
        message,
        _proposed("The $100 payment is blocked."),
        _proposed("The -$100 payment is blocked."),
    )

    assert rejected == []
    claims = {draft.claim.text: draft.claim for draft in drafts}
    positive = claims["The $100 payment is blocked."]
    negative = claims["The -$100 payment is blocked."]
    assert positive.claim_id != negative.claim_id
    assert (positive.sources[0].start, positive.sources[0].end) == plus
    assert (negative.sources[0].start, negative.sources[0].end) == minus
    known = {claim.claim_id: claim for claim in claims.values()}
    for claim in claims.values():
        assert pilot.claim_problems(claim, messages, known) == []

    # The same two claims, each stored at the row of the other.
    swapped = [
        positive.model_copy(update={"sources": negative.sources}),
        negative.model_copy(update={"sources": positive.sources}),
    ]
    for claim in swapped:
        problems = pilot.claim_problems(claim, messages, known)
        assert len(problems) == 1
        assert "the claim names another" in problems[0]


def test_a_claim_that_names_neither_amount_is_dropped_between_two_rows():
    drafts, _, rejected = _extracted(
        _rows("-$100", "$250"),
        _proposed("A payment is blocked.").model_copy(update={"people": []}),
    )

    assert drafts == []
    assert [drop.reason for drop in rejected] == [
        extraction.RejectReason.AMBIGUOUS_QUOTE
    ]


LEDGER = DECISION.model_copy(
    update={
        "id": "m-ledger",
        "body": (
            "The net of all 3\ncontracts is (4809) as of Feb 2002.  "
            "The imblance was (2110)  as of Nov\n2001.\n\n"
            "Fees are $5.50.\n\n"
            "1250-08 (35,679 Dth/d):\nzeroed out\n"
        ),
    }
)


@pytest.mark.parametrize(
    ("text", "quote"),
    [
        # The digits of an amount a ledger writes as negative.
        ("The imbalance was 2110 as of November 2001.", "2110"),
        ("The net of the contracts is 4809.", "4809"),
        # A decimal cut at its point.
        ("Fees are $5.", "Fees are $5."),
        # The end of a contract number that starts its line.
        ("The volume is 35,679 Dth/d.", "08 (35,679 Dth/d):"),
    ],
)
def test_part_of_a_number_is_no_source_proposed_or_stored(
    text: str, quote: str
):
    drafts, _, rejected = _extracted(LEDGER, _proposed(text, quote))

    assert drafts == []
    assert [drop.reason for drop in rejected] == [
        extraction.RejectReason.QUOTE_NOT_FOUND
    ]

    # The same place, had it been stored: the check of a stored source
    # refuses it too.
    stored = _claim(LEDGER, quote, text)
    problems = pilot.claim_problems(
        stored, {LEDGER.id: LEDGER}, {stored.claim_id: stored}
    )
    assert problems == [f"span in {LEDGER.id} cuts a word or a number"]


@pytest.mark.parametrize(
    ("text", "quote"),
    [
        ("The imbalance was (2110) as of November 2001.", "(2110)"),
        (
            "The imbalance was (2110) as of November 2001.",
            "The imblance was (2110)  as of Nov\n2001.",
        ),
        ("Fees are $5.50.", "Fees are $5.50."),
        ("Fees are $5.50.", "Fees are $5.50"),
        ("1250-08 has 35,679 Dth/d.", "1250-08 (35,679 Dth/d):"),
        ("The volume is 35,679 Dth/d.", "35,679 Dth/d"),
    ],
)
def test_the_whole_number_is_a_source_proposed_and_stored(
    text: str, quote: str
):
    drafts, _, rejected = _extracted(LEDGER, _proposed(text, quote))

    assert rejected == []
    claim = drafts[0].claim
    assert " ".join(claim.sources[0].quote.split()) == " ".join(quote.split())
    assert (
        pilot.claim_problems(
            claim, {LEDGER.id: LEDGER}, {claim.claim_id: claim}
        )
        == []
    )


# The three places the review named, in the mail as it is stored.
_REAL_CUTS = [
    # H3: the digits of "(2110)", an imbalance written as negative.
    ("m-d662670fd4", 987, 991, "2110"),
    # Pilot p19: the digits of "(15930)" in a table row.
    ("m-80bc470560", 67, 72, "15930"),
    # Pilot p12: from inside "1250-08", which starts its line.
    ("m-0c36349fa2", 176, 194, "08 (35,679 Dth/d):"),
]


@pytest.mark.parametrize(("message_id", "start", "end", "passage"), _REAL_CUTS)
def test_the_places_the_review_named_are_no_source_in_the_real_mail(
    message_id: str, start: int, end: int, passage: str
):
    message = next(
        one
        for one in jsonl_mailbox.JsonlMailbox(_MESSAGES).all_messages()
        if one.id == message_id
    )
    assert message.body[start:end] == passage

    assert spans.misplaced(message.body, start, end, "Anything.") == (
        "cuts a word or a number"
    )
    drafts, _, rejected = _extracted(
        message, _proposed(f"The figure is {passage}.", passage)
    )
    assert drafts == []
    assert [drop.reason for drop in rejected] == [
        extraction.RejectReason.QUOTE_NOT_FOUND
    ]
    # With the parentheses or the whole contract number it is a source.
    whole = {
        "2110": "The imblance was (2110)",
        "15930": ".3924 (15930)  Emporia Telescoped (Williams FS Supply)",
        "08 (35,679 Dth/d):": "1250-08 (35,679 Dth/d):",
    }[passage]
    drafts, _, rejected = _extracted(
        message, _proposed("The figure is as the mail writes it.", whole)
    )
    assert rejected == []
    source = drafts[0].claim.sources[0]
    assert source.start <= start and end <= source.end
