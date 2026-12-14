"""Finding a quote in the text it claims to come from.

A model copies a quote with small changes: a line break becomes a space,
a capital becomes a small letter. The search ignores those and nothing
else, so a quote that is found is really in the text.

A model also shortens a table row: "Total $19,657.03" for a row that
holds another column between the two. `occurrences_in_line` finds such a
quote when all its words stand on one line in the same order, close
together.

Being in the text is not enough to cite a place. Two more rules decide
where a claim's quote is cited:

- **Whole.** A place counts only when the quote does not begin or end
  inside a word, a number or a signed amount there. "RTS1" is not in
  "RTS12", "100" is not in "1,100", "$5." is not in "$5.50", and
  "$100" is not in "-$100" or in "($100)", which is how a ledger writes
  a negative amount.
- **The place the claim names.** When the quote stands whole in several
  places, as one sentence under two headings, `choose` takes the place
  whose lines above hold what the claim says beyond its quote: the
  contract number of the heading, say. A figure the text holds under
  both signs counts only under the sign the claim gives it: a claim
  about "-$100" is not placed under the heading "$100". When the text
  does not tell the places apart, no place is chosen.
"""

from collections.abc import Iterable, Sequence
import re

# How much longer than its quote a passage found in a line may be.
_SKIP_FACTOR = 2
_SKIP_EXTRA = 20
# How far above a place `choose` reads for what the claim names.
CONTEXT_CHARS = 400
_CURRENCY = "$€£"
# Between two letters or digits these join them into one word or id.
_JOINERS = "-'’@"
# Between two digits these are part of one number, date or time.
_IN_NUMBERS = ".,/:"
# What a number is written with, besides its digits.
_IN_AMOUNTS = _IN_NUMBERS + _CURRENCY + "%"
_WORD = re.compile(r"[a-z]{3,}")
_NOT_ALNUM = re.compile(r"[^A-Z0-9]")
# A token that is a negative figure: "-100", "-$100", "$-100", and a
# figure alone in parentheses, "(100)" or "($1,100.50)".
_NEGATIVE = re.compile(
    r"""^["'(\[]*(?:
        -[$€£]?[\d.]
        | [$€£]-[\d.]
        | \([$€£]?\d[\d.,]*%?\)[.,;:!?"'\]]*$
    )""",
    re.VERBOSE,
)
# A token that is one plain number, whatever stands around it: "$100.00",
# "(2,110)", "-5%", "100.". Its number is the first group.
_AMOUNT = re.compile(
    r"""^["'(\[]*[-+]?[$€£]?[-+]?
        (\d[\d,]*(?:\.\d+)?|\.\d+)
        %?[)\]"'.,;:!?]*$""",
    re.VERBOSE,
)


def _plain(text: str) -> tuple[str, list[int]]:
    """Lower case with runs of white space as one space, and a position map.

    Returns:
        The plain text, and for each of its letters the position of that
        letter in the original text.
    """
    letters: list[str] = []
    positions: list[int] = []
    gap = False
    for position, letter in enumerate(text):
        if letter.isspace():
            gap = bool(letters)
            continue
        if gap:
            letters.append(" ")
            positions.append(position - 1)
            gap = False
        lowered = letter.lower()
        letters.append(lowered if len(lowered) == 1 else letter)
        positions.append(position)
    return "".join(letters), positions


def find(text: str, quote: str) -> tuple[int, int] | None:
    """Finds a quote in a text, ignoring case and the shape of white space.

    Args:
        text: The text to search, such as the body of a message.
        quote: What should occur in it.

    Returns:
        Where the first occurrence starts and ends in `text`, so that
        `text[start:end]` is the quoted passage. None when the quote does
        not occur, or is empty.
    """
    plain_text, positions = _plain(text)
    plain_quote, _ = _plain(quote)
    if not plain_quote:
        return None
    found = plain_text.find(plain_quote)
    if found < 0:
        return None
    last = found + len(plain_quote) - 1
    return positions[found], positions[last] + 1


def _wordlike(letter: str) -> bool:
    return letter.isalnum() or letter == "_"


def _numbers_a_line(text: str, hyphen: int) -> bool:
    """True when the hyphen follows a number that starts its line: "5-How".

    Only before a word. Before a digit the hyphen joins an id or begins
    an amount: "1250-08" at the start of a line is one contract number.
    """
    after = text[hyphen + 1] if hyphen + 1 < len(text) else " "
    if after.isdigit() or after in _CURRENCY:
        return False
    start = hyphen
    while start > 0 and text[start - 1].isdigit():
        start -= 1
    if start == hyphen:
        return False
    while start > 0 and text[start - 1] in " \t":
        start -= 1
    return start == 0 or text[start - 1] in "\r\n"


def _closes(text: str, start: int) -> bool:
    """True when the figure that begins at `start` ends at a ")".

    With a "(" before it, that is a figure alone in parentheses, the
    way a ledger writes a negative amount: "(2110)", "($1,100.50)".
    """
    position = start
    while position < len(text) and (
        text[position].isdigit() or text[position] in _IN_AMOUNTS
    ):
        position += 1
    return position < len(text) and text[position] == ")"


def _opens(text: str, end: int) -> bool:
    """True when the figure that ends at `end` begins at a "("."""
    position = end - 1
    while position >= 0 and (
        text[position].isdigit() or text[position] in _IN_AMOUNTS
    ):
        position -= 1
    return position >= 0 and text[position] == "("


def cuts(text: str, start: int, end: int) -> bool:
    """True when `text[start:end]` begins or ends inside something whole.

    Something whole is a word, an id such as "1250-08", a number with
    its separators, or an amount with its sign. The sign is a "-" or
    "+" before it, or the parentheses around a figure that stands alone
    in them. A passage that cuts one says another thing than the text
    does there.
    """
    if end <= start:
        return True

    def at(position: int) -> str:
        return text[position] if 0 <= position < len(text) else " "

    first, last = text[start], text[end - 1]
    before, before2 = at(start - 1), at(start - 2)
    after, after2 = at(end), at(end + 1)
    if _wordlike(first):
        if _wordlike(before):
            return True
        if (
            before in _JOINERS
            and _wordlike(before2)
            and not (before == "-" and _numbers_a_line(text, start - 1))
        ):
            return True
        if first.isdigit() and before in _IN_NUMBERS and before2.isdigit():
            return True
        # ".5" is not "5": the point that begins a number is part of it.
        if first.isdigit() and before == "." and not before2.isalpha():
            return True
    # A separator between two digits is inside one number: ".50" does
    # not begin in "5.50", and "$5." does not end there.
    if first in _IN_NUMBERS and before.isdigit() and at(start + 1).isdigit():
        return True
    if last in _IN_NUMBERS and at(end - 2).isdigit() and after.isdigit():
        return True
    if first.isdigit() or first in _CURRENCY:
        sign = start - 1
        while sign >= 0 and text[sign] in _CURRENCY:
            sign -= 1
        if at(sign) in "-+" and not _numbers_a_line(text, sign):
            return True
        if at(sign) == "(" and _closes(text, start):
            return True
    if last in _CURRENCY and after.isdigit():
        return True
    if last in "-+" and (after.isdigit() or after in _CURRENCY):
        return True
    if _wordlike(last):
        if _wordlike(after):
            return True
        if after in _JOINERS and _wordlike(after2):
            return True
        if last.isdigit() and after in _IN_NUMBERS and after2.isdigit():
            return True
        if last.isdigit() and after == "%":
            return True
    return (
        (last.isdigit() or last == "%") and after == ")" and _opens(text, end)
    )


def occurrences(text: str, quote: str) -> list[tuple[int, int]]:
    """Every place a quote stands whole in a text, in order.

    Case and the shape of white space are ignored, as in `find`. A place
    where the quote cuts a word, a number or a signed amount is left
    out: see `cuts`.
    """
    plain_text, positions = _plain(text)
    plain_quote, _ = _plain(quote)
    if not plain_quote:
        return []
    found: list[tuple[int, int]] = []
    at = plain_text.find(plain_quote)
    while at >= 0:
        last = at + len(plain_quote) - 1
        place = (positions[at], positions[last] + 1)
        if not cuts(text, *place):
            found.append(place)
        at = plain_text.find(plain_quote, at + 1)
    return found


def _whole_word(line: str, word: str, start: int) -> int:
    """Where `word` next stands whole in `line` from `start`, or -1."""
    at = line.find(word, start)
    while at >= 0 and cuts(line, at, at + len(word)):
        at = line.find(word, at + 1)
    return at


def _whole_word_before(line: str, word: str, end: int) -> int:
    """Where `word` last stands whole in `line` before `end`, or -1."""
    at = line.rfind(word, 0, end)
    while at >= 0 and cuts(line, at, at + len(word)):
        at = line.rfind(word, 0, at + len(word) - 1)
    return at


def occurrences_in_line(text: str, quote: str) -> list[tuple[int, int]]:
    """Every line that holds the words of a quote, in order and whole.

    For a quote that leaves out part of a line. Every word of the quote
    must stand whole on the line, in the quote's order, and the passage
    from the first to the last may not be much longer than the quote.

    Args:
        text: The text to search.
        quote: What should occur in it. Needs at least two words.

    Returns:
        Where each passage starts and ends in `text`, at most one per
        line, in order.
    """
    words = quote.lower().split()
    if len(words) < 2:
        return []
    longest = _SKIP_FACTOR * len(" ".join(words)) + _SKIP_EXTRA
    found: list[tuple[int, int]] = []
    offset = 0
    for line in text.splitlines(keepends=True):
        lowered = line.lower()
        # Forward: the earliest place the last word can end.
        end = 0
        last = -1
        for word in words:
            last = _whole_word(lowered, word, end)
            if last < 0:
                break
            end = last + len(word)
        if last >= 0:
            # Backward from there: the latest place the first word starts.
            start = last
            for word in reversed(words[:-1]):
                start = _whole_word_before(lowered, word, start)
            if end - start <= longest:
                found.append((offset + start, offset + end))
        offset += len(line)
    return found


def find_in_line(text: str, quote: str) -> tuple[int, int] | None:
    """The first line that holds the words of a quote: see the plural."""
    found = occurrences_in_line(text, quote)
    return found[0] if found else None


def _figures(text: str) -> set[tuple[str, bool]]:
    """The numbers and ids of a text, each with whether it is negative.

    "1250-08" and "125008" are one id. "$100.00" and "100" are one
    amount, and "1.5" is not "15". "-$100" and "($100)" are the
    negative of "$100".
    """
    found: set[tuple[str, bool]] = set()
    for token in text.upper().split():
        amount = _AMOUNT.match(token)
        if amount is not None:
            plain = amount[1].replace(",", "")
            if "." in plain:
                plain = plain.rstrip("0").rstrip(".")
            plain = plain.lstrip("0") or "0"
        else:
            plain = _NOT_ALNUM.sub("", token)
        if any(letter.isdigit() for letter in plain):
            found.add((plain, _NEGATIVE.match(token) is not None))
    return found


def _plain_figures(figures: Iterable[tuple[str, bool]]) -> set[str]:
    return {plain for plain, _ in figures}


def _words(names: Iterable[str]) -> set[str]:
    return {word for name in names for word in _WORD.findall(name.lower())}


def choose(
    text: str,
    found: Sequence[tuple[int, int]],
    says: str,
    quote: str,
    names: Iterable[str] = (),
) -> tuple[int, int] | None:
    """Picks the place a claim is about, among the places of its quote.

    A table or a list repeats one line under several headings. The
    claim says which heading it means: it names a contract number or a
    party that its quote does not hold. Each place is read together
    with the text above it, back to the place before it and at most
    `CONTEXT_CHARS` far, and with the rest of its own line: in a row
    such as "Adjustment  -$100" the amount belongs to the label before
    it, not to the row below. The place whose reading holds the most
    of the numbers and ids the claim names is taken. The names of the
    claim decide between places that are equal in those.

    A figure that the text holds under both signs, "$100" in one row
    and "-$100" in another, is two figures. A reading holds it for the
    claim only under the claim's sign, so the names never decide
    between an amount and its opposite. A figure the text holds under
    one sign only is the same figure however the claim writes it: a
    contract number in parentheses is not a negative number.

    Other words of the claim decide nothing. A word such as "was" is
    above one place and not the other by chance.

    Args:
        text: The text the places are in.
        found: The places, as `occurrences` gives them.
        says: The claim's own sentence, for its numbers and ids.
        quote: The quote that was searched for.
        names: The people, organizations and projects the claim is
            about.

    Returns:
        The place. None when there is none, or when two places are
        equally good: the text then does not say which one the claim
        is about, and citing either could cite the wrong heading.
    """
    places = sorted(found)
    if len(places) <= 1:
        return places[0] if places else None
    in_quote = _plain_figures(_figures(quote))
    figures = {figure for figure in _figures(says) if figure[0] not in in_quote}
    everywhere = _figures(text)
    both_signs = {
        plain
        for plain, negative in everywhere
        if (plain, not negative) in everywhere
    }
    words = _words(names) - _words([quote])
    scores: list[tuple[int, int]] = []
    previous_end = 0
    for index, (start, end) in enumerate(places):
        # The rest of the line is this place's, unless the next place
        # stands on the same line: then nothing says whose it is.
        line_end = text.find("\n", end)
        line_end = len(text) if line_end < 0 else line_end
        later = places[index + 1][0] if index + 1 < len(places) else len(text)
        reading_end = line_end if later >= line_end else end
        reading = text[max(previous_end, start - CONTEXT_CHARS) : reading_end]
        held = _figures(reading)
        held_plain = _plain_figures(held)
        shared = sum(
            1
            for figure in figures
            if (
                figure in held
                if figure[0] in both_signs
                else figure[0] in held_plain
            )
        )
        scores.append((shared, len(words & _words([reading]))))
        previous_end = reading_end
    best = max(scores)
    if scores.count(best) != 1:
        return None
    return places[scores.index(best)]


def misplaced(
    text: str, start: int, end: int, says: str, names: Iterable[str] = ()
) -> str | None:
    """What is wrong with citing `text[start:end]` for a claim, if anything.

    The check of a stored source: the passage must be whole there, and
    when it stands whole in other places too, this must be the place
    `choose` takes for the claim.

    Returns:
        The problem in a few words. None when the place is sound.
    """
    if cuts(text, start, end):
        return "cuts a word or a number"
    passage = text[start:end]
    places = occurrences(text, passage)
    if len(places) <= 1:
        return None
    chosen = choose(text, places, says, passage, names)
    if chosen is None:
        return "stands in more than one place, and the claim does not say which"
    if chosen != (start, end):
        return "stands in more than one place, and the claim names another"
    return None


def other_sign(says: str, passage: str) -> list[str]:
    """The figures a sentence gives under another sign than its passage.

    "(15930)" in the passage and "15930" in the sentence, say. A
    measure for a reader, not a check: a sentence may put the sign in
    words, "a deduction of $388,116.00" for "($388,116.00)", and code
    cannot tell that from a sign that was lost.

    Returns:
        The figures, without their sign, in order.
    """
    said = _figures(says)
    return sorted(
        plain
        for plain, negative in _figures(passage)
        if (plain, not negative) in said and (plain, negative) not in said
    )


def overlap(one: tuple[int, int], other: tuple[int, int]) -> int:
    """How many positions two spans share."""
    return max(0, min(one[1], other[1]) - max(one[0], other[0]))
