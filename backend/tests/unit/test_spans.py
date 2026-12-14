import pytest

from utility_driven_rag_agent.gathering.domain import spans

TEXT = "Hi Chris,\n\nWe will supply MCV 1.  We will NOT supply\nMCV 2.\nEd"


def test_a_quote_is_found_where_it_stands():
    found = spans.find(TEXT, "We will supply MCV 1.")

    assert found is not None
    assert TEXT[found[0] : found[1]] == "We will supply MCV 1."


def test_line_breaks_double_spaces_and_case_do_not_hide_a_quote():
    found = spans.find(TEXT, "we will not supply mcv 2.")

    assert found is not None
    assert TEXT[found[0] : found[1]] == "We will NOT supply\nMCV 2."


def test_a_quote_with_spaces_around_it_is_found_without_them():
    found = spans.find(TEXT, "  \n Ed ")

    assert found is not None
    assert TEXT[found[0] : found[1]] == "Ed"


def test_words_that_are_not_there_are_not_found():
    assert spans.find(TEXT, "We will supply MCV 3.") is None
    assert spans.find(TEXT, "We will supply MCV2.") is None
    assert spans.find(TEXT, "") is None
    assert spans.find(TEXT, "  \n ") is None
    assert spans.find("", "anything") is None


def test_the_first_of_two_occurrences_is_returned():
    found = spans.find("no. No. NO.", "no.")

    assert found == (0, 3)


def test_overlap_counts_shared_positions():
    assert spans.overlap((0, 10), (5, 20)) == 5
    assert spans.overlap((0, 5), (5, 9)) == 0
    assert spans.overlap((3, 4), (0, 100)) == 1


ROW = "Day\tVolume\t\t\tAmount\nTotal\t5367\t\t\t\t\t$19,657.03\nThanks"


def test_a_quote_that_skips_a_column_is_found_on_its_line():
    assert spans.find(ROW, "Total $19,657.03") is None

    found = spans.find_in_line(ROW, "Total $19,657.03")

    assert found is not None
    assert ROW[found[0] : found[1]] == "Total\t5367\t\t\t\t\t$19,657.03"


def test_words_on_two_lines_or_in_another_order_are_not_found_in_a_line():
    assert spans.find_in_line(ROW, "Amount Total") is None
    assert spans.find_in_line(ROW, "$19,657.03 Total") is None
    assert spans.find_in_line(ROW, "Total $19,657.04") is None
    assert spans.find_in_line(ROW, "Total") is None


def test_words_far_apart_on_a_line_are_not_a_quote():
    line = "Total of the first deal, " + "and more words " * 12 + "is 5367."

    assert spans.find_in_line(line, "Total 5367") is None


def test_the_passage_found_in_a_line_is_the_shortest_that_ends_first():
    line = "Total Total 5367 and 5367"

    found = spans.find_in_line(line, "Total 5367")

    assert found is not None
    assert found == (6, 16)


# --- A place counts only where the quote is whole -------------------------
#
# CP2 review: a quote was cited at its first occurrence as a substring.
# "Rate Schedule RTS1" was cited inside "Rate Schedule RTS12", which is
# another contract's row.

TABLE = (
    "ENA Contract\t\t125005\nRate Schedule\t\tRTS12\nMDQ\t\t\t2,017\n\n"
    "ENA Contract\t\t125008\nRate Schedule\t\tRTS1\nMDQ\t\t\t35,465\n"
)


def test_a_quote_is_not_found_inside_a_longer_word():
    found = spans.occurrences(TABLE, "Rate Schedule RTS1")

    assert len(found) == 1
    start, end = found[0]
    assert TABLE[start:end] == "Rate Schedule\t\tRTS1"
    assert TABLE[end] == "\n"
    # The old search took the first place, inside "RTS12".
    assert spans.find(TABLE, "Rate Schedule RTS1") != found[0]


@pytest.mark.parametrize(
    ("text", "quote"),
    [
        ("The fee is 1,100 a day.", "100 a day"),
        ("The fee is 100.50 a day.", "The fee is 100"),
        ("The adjustment is -$100 for June.", "$100 for June"),
        ("The adjustment is -$100 for June.", "100 for June"),
        ("The adjustment is +100 for June.", "100 for June"),
        ("Contract 1250-08 is released.", "08 is released"),
        ("Contract 1250-08 is released.", "Contract 1250"),
        ("The offer is non-binding.", "binding"),
        ("Fuel is 5% in June.", "Fuel is 5"),
        ("Zeroed out on 12/04/01 for good.", "04/01 for good"),
        ("Meet at 10:30 tomorrow.", "Meet at 10"),
        ("We don't pay.", "We don"),
        ("Pay robin_z today.", "Pay robin"),
        ("unpaid invoices", "paid invoices"),
    ],
)
def test_a_quote_that_cuts_a_word_a_number_or_a_sign_has_no_place(
    text: str, quote: str
):
    assert spans.find(text, quote) is not None
    assert spans.occurrences(text, quote) == []


@pytest.mark.parametrize(
    ("text", "quote"),
    [
        ("The fee is 100. Pay it.", "The fee is 100"),
        ("The fee is $100 a day.", "100 a day"),
        ("It is (35,679 Dth/d) now.", "35,679 Dth/d"),
        ("Prices rose - 100 units were sold.", "100 units"),
        ('He said "pay it" twice.', "pay it"),
        ("Pay it, then call.", "Pay it"),
        ("Questions:\n\n5-How is it priced?\n", "How is it priced?"),
        ("  12-CES has left the market.", "CES has left"),
        ("Fuel: 5 % in June.", "Fuel: 5"),
    ],
)
def test_a_quote_between_whole_words_has_its_place(text: str, quote: str):
    found = spans.occurrences(text, quote)

    assert len(found) == 1
    assert " ".join(text[found[0][0] : found[0][1]].split()) == quote


def test_a_number_that_starts_a_line_is_a_list_number_and_nothing_else_is():
    assert spans.occurrences("3-CES left.", "CES left") == [(2, 10)]
    # Not at the start of a line: the hyphen joins.
    assert spans.occurrences("Zone 3-CES left.", "CES left") == []


def test_every_whole_place_is_found_in_order():
    text = "Pay it.\nDo not pay it.\nPay IT\nnow."

    found = spans.occurrences(text, "pay it")

    assert [text[start:end] for start, end in found] == [
        "Pay it",
        "pay it",
        "Pay IT",
    ]
    assert spans.occurrences(text, "") == []


def test_a_word_of_a_shortened_row_must_be_whole_too():
    rows = (
        "Delivery Point\t\tClinton #020110  -        11,000 MDQ\n"
        "Delivery Point\t\tRevere #020116  -        1,000 MDQ\n"
    )

    found = spans.occurrences_in_line(rows, "Delivery Point 1,000 MDQ")

    # "1,000" is not in "11,000".
    assert len(found) == 1
    assert "Revere" in rows[found[0][0] : found[0][1]]
    assert spans.find_in_line(rows, "Delivery Point 1,000 MDQ") == found[0]


# --- The place a claim names ----------------------------------------------
#
# CP2 review: one sentence stands under two contract headings. A claim
# about the second contract was cited under the first.

NOMS = (
    "Hi Chris\n\nPursuant to our conversation, the last nom activity was:"
    "\n\n1250-05 (2,017 Dth/d):\n"
    '"jcollins" zeroed out the nom on 12/04/01 for the 12/05/01 gas day\n\n'
    "1250-08 (35,679 Dth/d):\n"
    '"jcollins" zeroed out the nom on 12/04/01 for the 12/05/01 gas day\n\n'
    "take care\n"
)
ZEROED = '"jcollins" zeroed out the nom on 12/04/01 for the 12/05/01 gas day'


def _under(heading: str) -> tuple[int, int]:
    start = NOMS.index(ZEROED, NOMS.index(heading))
    return start, start + len(ZEROED)


def test_a_repeated_quote_is_cited_under_the_heading_its_claim_names():
    places = spans.occurrences(NOMS, ZEROED)
    assert places == [_under("1250-05"), _under("1250-08")]

    second = spans.choose(
        NOMS, places, "The nom for 1250-08 was zeroed out by jcollins.", ZEROED
    )
    first = spans.choose(
        NOMS, places, "The nom for 1250-05 was zeroed out by jcollins.", ZEROED
    )
    # The id is the same contract however it is written.
    plain = spans.choose(
        NOMS, places, "Contract 125008: jcollins zeroed out the nom.", ZEROED
    )
    by_volume = spans.choose(
        NOMS, places, "The 35,679 Dth/d nom was zeroed out.", ZEROED
    )

    assert second == _under("1250-08")
    assert first == _under("1250-05")
    assert plain == _under("1250-08")
    assert by_volume == _under("1250-08")


def test_a_claim_that_does_not_tell_the_places_apart_gets_no_place():
    places = spans.occurrences(NOMS, ZEROED)

    assert spans.choose(NOMS, places, "jcollins zeroed out a nom.", ZEROED) is (
        None
    )
    # A name that stands in the quote itself is at both places.
    assert (
        spans.choose(
            NOMS, places, "A nom was zeroed.", ZEROED, names=["jcollins"]
        )
        is None
    )


def test_one_place_needs_no_choosing_and_no_place_gives_none():
    one = spans.occurrences(NOMS, "take care")

    assert spans.choose(NOMS, one, "Anything.", "take care") == one[0]
    assert spans.choose(NOMS, [], "Anything.", "take care") is None


def test_the_names_of_a_claim_decide_where_no_number_does():
    text = (
        "Iroquois:\nthe nom was zeroed out\n\n"
        "Tennessee:\nthe nom was zeroed out"
    )
    quote = "the nom was zeroed out"
    places = spans.occurrences(text, quote)
    says = "The Tennessee nom was zeroed out."

    chosen = spans.choose(
        text, places, says, quote, names=["Tennessee Gas Pipeline"]
    )

    assert chosen == places[1]
    # Without the name nothing tells the places apart. The word
    # "Tennessee" in the sentence alone is not trusted to.
    assert spans.choose(text, places, says, quote) is None


def test_an_everyday_word_above_one_place_decides_nothing():
    # "was" stands above the first place only: "the last nom activity
    # was:". It is in the claim too, and means nothing.
    places = spans.occurrences(NOMS, ZEROED)

    chosen = spans.choose(NOMS, places, "On 12/04/01 a nom was zeroed.", ZEROED)

    assert chosen is None


def test_a_shortened_row_is_chosen_by_what_the_row_itself_holds():
    rows = (
        "Delivery Point\t\tClinton #020110  -        1,000 MDQ\n"
        "Delivery Point\t\tLeominster #020111  -  1,000 MDQ\n"
    )
    quote = "Delivery Point 1,000 MDQ"
    places = spans.occurrences_in_line(rows, quote)
    assert len(places) == 2

    by_number = spans.choose(
        rows, places, "Delivery point #020111 has 1,000 MDQ.", quote
    )
    by_name = spans.choose(
        rows, places, "A point has 1,000 MDQ.", quote, names=["Leominster"]
    )

    assert by_number == places[1]
    assert by_name == places[1]
    assert spans.choose(rows, places, "A point has 1,000 MDQ.", quote) is None


def test_a_stored_source_is_checked_for_its_place():
    wrong = _under("1250-05")
    right = _under("1250-08")
    says = "The nom activity for 1250-08 was that jcollins zeroed it out."

    assert spans.misplaced(NOMS, *right, says) is None
    assert "the claim names another" in (
        spans.misplaced(NOMS, *wrong, says) or ""
    )
    assert "does not say which" in (
        spans.misplaced(NOMS, *wrong, "jcollins zeroed out a nom.") or ""
    )
    cut = spans.find(TABLE, "Rate Schedule RTS1")
    assert cut is not None
    assert spans.misplaced(TABLE, *cut, "125008 is RTS1.") == (
        "cuts a word or a number"
    )
    whole = spans.occurrences(TABLE, "Rate Schedule RTS1")[0]
    assert spans.misplaced(TABLE, *whole, "125008 is RTS1.") is None


# --- Part of a number, and the sign of a heading ---------------------------
#
# CP2 revalidation: "Fees are $5." was cited inside "Fees are $5.50.",
# the digits of "(2110)" without the parentheses that make it negative,
# and "08 (35,679 Dth/d):" from inside the contract "1250-08" at the
# start of a line. And of two rows under "-$100" and "$100", a claim
# was placed by a name, under the amount with the other sign.

LEDGER = (
    "The net of all 3\ncontracts is (4809) as of Feb 2002.  "
    "The imblance was (2110)  as of Nov\n2001."
)
HEADED = (
    'and\nforward\n\n1250-08 (35,679 Dth/d):\n"jcollins" zeroed out the nom'
)


@pytest.mark.parametrize(
    ("text", "quote"),
    [
        ("Fees are $5.50.", "Fees are $5."),
        ("Fees are $5.50.", "Fees are $5"),
        ("Fees are $5.50 a day.", ".50 a day"),
        ("Fees are $5.50 a day.", "50 a day"),
        ("Fuel is .5% in June.", "5% in June"),
        ("Meet at 10:30 tomorrow.", "Meet at 10:"),
        ("The fee is 1,100 a day.", "The fee is 1,"),
        ("The fee is $100 a day.", "The fee is $"),
        ("The adjustment is -$100.", "The adjustment is -"),
        (LEDGER, "2110"),
        (LEDGER, "4809"),
        (LEDGER, "was (2110"),
        (LEDGER, "2110)  as of Nov"),
        (".3924 (15930)  Emporia Telescoped", "15930"),
        (".3924 (15930)  Emporia Telescoped", "3924 (15930)"),
        ("It is ($1,100.50) now.", "$1,100.50"),
        ("It is ($1,100.50) now.", "1,100.50"),
        ("Fuel is (5%) lower.", "5%"),
        (HEADED, "08 (35,679 Dth/d):"),
        ("1250-08 is released.", "08 is released"),
        ("5-$100 was paid.", "$100 was paid"),
    ],
)
def test_a_quote_that_holds_part_of_a_number_has_no_place(
    text: str, quote: str
):
    assert spans.find(text, quote) is not None
    assert spans.occurrences(text, quote) == []
    found = spans.find(text, quote)
    assert found is not None
    assert spans.misplaced(text, *found, "Anything.") == (
        "cuts a word or a number"
    )


@pytest.mark.parametrize(
    ("text", "quote"),
    [
        ("Fees are $5. Pay them.", "Fees are $5."),
        ("Fees are $5.", "Fees are $5."),
        ("Fees are $5.50.", "Fees are $5.50."),
        ("Fees are $5.50.", "Fees are $5.50"),
        ("Fees are $5.50, due now.", "Fees are $5.50,"),
        ("Fuel is .5% in June.", ".5% in June"),
        ("See item 3. 5 units were sold.", "5 units were sold"),
        (LEDGER, "(2110)"),
        (LEDGER, "The imblance was (2110)"),
        (LEDGER, "contracts is (4809) as of Feb 2002"),
        (".3924 (15930)  Emporia Telescoped", "(15930)  Emporia"),
        ("It is ($1,100.50) now.", "($1,100.50)"),
        ("It is (35,679 Dth/d) now.", "35,679 Dth/d"),
        ("Paid (on 12/04/01) in full.", "on 12/04/01"),
        ("Call me (see page 12) today.", "see page 12"),
        (HEADED, "1250-08 (35,679 Dth/d):"),
        ("Questions:\n\n5-How is it priced?\n", "How is it priced?"),
        ("  12-CES has left the market.", "CES has left"),
    ],
)
def test_a_whole_number_with_its_point_and_its_sign_has_its_place(
    text: str, quote: str
):
    found = spans.occurrences(text, quote)

    assert len(found) == 1
    assert " ".join(text[found[0][0] : found[0][1]].split()) == (
        " ".join(quote.split())
    )
    assert spans.misplaced(text, *found[0], "Anything.") is None


MINUS_FIRST = "Hi Sam,\n-$100\nPayment blocked\n\n$100\nPayment blocked"
PLUS_FIRST = "Hi Sam,\n$100\nPayment blocked\n\n-$100\nPayment blocked"
BLOCKED = "Payment blocked"
SAYS_PLUS = "The $100 payment is blocked."
SAYS_MINUS = "The -$100 payment is blocked."


@pytest.mark.parametrize(
    ("text", "minus", "plus"),
    [(MINUS_FIRST, (14, 29), (36, 51)), (PLUS_FIRST, (36, 51), (13, 28))],
)
def test_a_row_under_an_amount_is_not_cited_under_its_opposite(
    text: str, minus: tuple[int, int], plus: tuple[int, int]
):
    places = spans.occurrences(text, BLOCKED)
    assert sorted(places) == sorted([minus, plus])

    # The name stands above the first row only. It decided before.
    for names in ([], ["Sam"]):
        assert spans.choose(text, places, SAYS_PLUS, BLOCKED, names) == plus
        assert spans.choose(text, places, SAYS_MINUS, BLOCKED, names) == minus
        assert spans.misplaced(text, *plus, SAYS_PLUS, names) is None
        assert spans.misplaced(text, *minus, SAYS_MINUS, names) is None
        # A stored citation under the other sign is a wrong source.
        assert "the claim names another" in (
            spans.misplaced(text, *minus, SAYS_PLUS, names) or ""
        )
        assert "the claim names another" in (
            spans.misplaced(text, *plus, SAYS_MINUS, names) or ""
        )


@pytest.mark.parametrize(
    "says",
    ["The ($100) payment is blocked.", "The payment of -100 is blocked."],
)
def test_a_negative_amount_is_one_figure_however_it_is_written(says: str):
    text = "($100)\nPayment blocked\n\n$100\nPayment blocked"
    places = spans.occurrences(text, BLOCKED)

    assert spans.choose(text, places, says, BLOCKED) == places[0]
    assert spans.choose(text, places, SAYS_PLUS, BLOCKED) == places[1]


def test_a_claim_with_neither_amount_still_gets_no_place_between_the_two():
    places = spans.occurrences(MINUS_FIRST, BLOCKED)

    assert spans.choose(
        MINUS_FIRST, places, "A payment is blocked.", BLOCKED
    ) is (None)
    # A name decides only between places that are equal in their figures.
    assert (
        spans.choose(
            MINUS_FIRST, places, "A payment is blocked.", BLOCKED, ["Sam"]
        )
        == places[0]
    )


def test_an_id_in_parentheses_is_not_a_negative_number():
    text = (
        "Contract (125005)\nThe nom was zeroed out\n\n"
        "Contract (125008)\nThe nom was zeroed out\n"
    )
    quote = "The nom was zeroed out"
    places = spans.occurrences(text, quote)

    # The text holds 125008 one way only, so the claim's plain number
    # is that number.
    assert (
        spans.choose(
            text, places, "For contract 1250-08 the nom was zeroed out.", quote
        )
        == places[1]
    )
    assert (
        spans.choose(
            text, places, "For contract 125005 the nom was zeroed out.", quote
        )
        == places[0]
    )


def test_a_sentence_that_gives_a_quoted_figure_another_sign_is_named():
    row = ".3924 (15930)  Emporia Telescoped"

    assert spans.other_sign("The volume is 15930.", row) == ["15930"]
    assert spans.other_sign("The volume is (15930).", row) == []
    assert spans.other_sign("The volume is -15930.", row) == []
    assert spans.other_sign("The volume is -$100.", "It is $100.") == ["100"]
    # A sentence that gives the figure both ways has kept the sign.
    assert spans.other_sign("It nets (15930), so 15930 less.", row) == []
    # A figure the sentence does not name at all is not a changed sign.
    assert spans.other_sign("A volume was telescoped.", row) == []
    # Words can carry the sign. Code does not read them: a measure only.
    assert spans.other_sign(
        "A deduction of $388,116.00.", "x $2.1562 = ($388,116.00)"
    ) == ["388116"]


@pytest.mark.parametrize(
    ("minus", "plus"),
    [
        ("-$100.00", "$100.00"),
        ("($100.00)", "$100.00"),
        ("(-$100)", "$100"),
        ("-100", "100."),
        ("$-1,100.50", "$1,100.50"),
    ],
)
def test_an_amount_is_the_same_amount_however_it_is_written(
    minus: str, plus: str
):
    # The claim writes "$100", the heading "$100.00". Read as two
    # figures, neither place held the claim's amount, and the name
    # above the first row decided for both claims again.
    text = f"Hi Sam,\n{minus}\nPayment blocked\n\n{plus}\nPayment blocked"
    places = spans.occurrences(text, BLOCKED)
    amount = plus.strip("$.").replace(".00", "")
    says_plus = f"The ${amount} payment is blocked."
    says_minus = f"The -${amount} payment is blocked."

    for names in ([], ["Sam"]):
        assert (
            spans.choose(text, places, says_plus, BLOCKED, names) == (places[1])
        )
        assert (
            spans.choose(text, places, says_minus, BLOCKED, names)
            == (places[0])
        )


def test_a_point_is_part_of_an_amount_when_places_are_told_apart():
    text = "Fuel 1.5%\nRate applies\n\nFuel 15%\nRate applies\n"
    places = spans.occurrences(text, "Rate applies")

    assert (
        spans.choose(text, places, "The 15% fuel rate applies.", "Rate applies")
        == places[1]
    )
    assert (
        spans.choose(
            text, places, "The 1.5% fuel rate applies.", "Rate applies"
        )
        == places[0]
    )


ROWS = "Hi Sam,\nPayment blocked  -$100\nPayment blocked  $100\n"


def test_an_amount_after_its_label_belongs_to_that_row():
    # The amount follows the quote on its line. Read only up to the end
    # of the quote, the second row held the amount of the first.
    places = spans.occurrences(ROWS, BLOCKED)
    assert len(places) == 2

    for names in ([], ["Sam"]):
        assert (
            spans.choose(ROWS, places, SAYS_MINUS, BLOCKED, names)
            == (places[0])
        )
        assert (
            spans.choose(ROWS, places, SAYS_PLUS, BLOCKED, names) == (places[1])
        )
    assert "the claim names another" in (
        spans.misplaced(ROWS, *places[1], SAYS_MINUS) or ""
    )
    assert "the claim names another" in (
        spans.misplaced(ROWS, *places[0], SAYS_PLUS) or ""
    )


def test_a_label_row_is_told_apart_by_the_id_that_follows_it():
    rows = (
        "Delivery Point\t\tClinton #020110  -        1,000 MDQ\n"
        "Delivery Point\t\tLeominster #020111  -  1,000 MDQ\n"
    )
    places = spans.occurrences(rows, "Delivery Point")

    assert (
        spans.choose(
            rows,
            places,
            "Delivery point #020111 has 1,000 MDQ.",
            "Delivery Point",
        )
        == places[1]
    )
    assert (
        spans.choose(
            rows,
            places,
            "Delivery point #020110 has 1,000 MDQ.",
            "Delivery Point",
        )
        == places[0]
    )


def test_two_places_on_one_line_are_read_up_to_their_own_end():
    # Nothing says whose the words between them are, so each place is
    # read with what stands before it, as places on two lines are.
    text = "For 1250-05 pay it, for 1250-08 pay it, then call."
    places = spans.occurrences(text, "pay it")

    assert spans.choose(text, places, "Pay 1250-08.", "pay it") == places[1]
    assert spans.choose(text, places, "Pay 1250-05.", "pay it") == places[0]
