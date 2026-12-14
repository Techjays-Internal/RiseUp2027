from utility_driven_rag_agent.gathering.domain import candidates
from utility_driven_rag_agent.gathering.domain import mail
from utility_driven_rag_agent.gathering.domain import needs

OWNER = "owner@example.com"


def _message(
    message_id: str = "m-a",
    *,
    body: str = "",
    quoted: str = "",
    sender: str = OWNER,
    to: tuple[str, ...] = ("client@example.com",),
    cc: tuple[str, ...] = (),
    thread_id: str = "t-1",
) -> mail.Message:
    return mail.Message(
        id=message_id,
        thread_id=thread_id,
        sent_at="2002-01-01T00:00:00Z",
        sender=sender,
        to=to,
        cc=cc,
        subject="Capacity release",
        body=body,
        quoted=quoted,
    )


def test_a_figure_has_one_spelling_however_it_was_written():
    found = candidates.figures("$22,000.00 then 22,000 then 22000.")

    assert found == ["22000"]


def test_short_numbers_are_not_figures_and_other_decimals_stay():
    found = candidates.figures("on 6/25 pay 10334.67 for 4,500 units")

    assert found == ["10334.67"]


def test_a_commitment_cue_in_new_text_is_found_in_raw_text():
    # mail.words drops both words of "Will do", so cues read the raw text.
    message = _message(body="Will do. Thanks for the info.")

    assert candidates.cue(needs.NeedKind.COMMITMENTS, message) is (
        candidates.Cue.NEW
    )


def test_a_cue_only_in_quoted_text_is_told_apart():
    message = _message(body="See below.", quoted="Can you send it by friday?")

    assert candidates.cue(needs.NeedKind.REQUESTS, message) is (
        candidates.Cue.QUOTED
    )
    assert candidates.cue(needs.NeedKind.COMMITMENTS, message) is (
        candidates.Cue.NONE
    )


def test_the_view_is_new_text_then_quoted_text_cut_to_size():
    message = _message(body="New  text.", quoted="Old\ntext. " * 200)

    shown = candidates.view(message)

    assert shown.startswith("New text. [quoted] Old text.")
    assert len(shown) == candidates.VIEW_CHARS


def test_people_are_everyone_on_the_trigger_but_the_owner():
    trigger = _message(
        sender="client@example.com", to=(OWNER,), cc=("boss@example.com",)
    )

    assert candidates.people(trigger, OWNER) == [
        "boss@example.com",
        "client@example.com",
    ]
    assert candidates.people(None, OWNER) == []


def test_a_message_quoted_in_full_by_a_taken_item_is_a_duplicate():
    original = _message(body="Rates are fixed until the end of the year.")
    reply = _message(
        "m-b",
        body="Agreed.",
        quoted="Rates are fixed  until the end\nof the year.",
    )

    assert candidates.is_duplicate(original, [reply])
    assert not candidates.is_duplicate(reply, [original])


def test_a_very_short_text_is_never_called_a_duplicate():
    short = _message(body="Yes.")
    other = _message("m-b", body="Yes. I will send it.")

    assert not candidates.is_duplicate(short, [other])


def test_a_hit_carries_the_facts_scoring_reads():
    message = _message(
        body="We will hold 35,465 Dth.",
        sender="client@example.com",
        to=(OWNER, "a@example.com"),
        cc=("b@example.com",),
    )

    hit = candidates.describe(
        message,
        owner=OWNER,
        people=["client@example.com"],
        share={needs.NeedKind.STATE: 0.75},
    )

    assert hit.cue[needs.NeedKind.COMMITMENTS] is candidates.Cue.NEW
    assert hit.figures == ["35465"]
    assert hit.shares_person and hit.owner_involved
    assert (hit.recipients, hit.new_chars) == (3, len(message.body))
    assert hit.share == {needs.NeedKind.STATE: 0.75}


def test_two_text_lookups_with_the_same_words_have_the_same_key():
    first = candidates.LookupRequest(
        route=candidates.Route.TRIGGER, query="Iroquois capacity", limit=50
    )
    second = candidates.LookupRequest(
        route=candidates.Route.NEED, query="capacity, IROQUOIS", limit=50
    )
    thread = candidates.LookupRequest(
        route=candidates.Route.THREAD, thread_id="t-1", limit=20
    )

    assert first.key() == second.key()
    assert thread.key() != first.key()
