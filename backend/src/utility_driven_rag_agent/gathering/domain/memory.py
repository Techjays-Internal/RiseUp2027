"""Compiled memory: claims, the keys code filters on, and the slice rule.

ADR-1217-1915. A claim is one short fact taken from mail, with its source.
At event time code picks the claims a run starts from. No model takes
part in that choice, so the same trigger, cutoff, scope, compiler version
and allowance always give the same ordered slice.

The filters, in order:

1. Eligibility: same mailbox, an allowed access scope, observed strictly
   before the cutoff.
2. Applicability: not replaced or cancelled by a claim that is itself
   eligible, and not past its own validity.
3. Match: the claim shares at least one key with the trigger. Each kind
   of key is a route. No single route is required, so a claim with a
   different amount is still found through its people or its contract.

Order: most matching routes first, then newest, then claim id.
`docs/plans/memory-filters.md` says the same in plain words.
"""

from collections.abc import Iterable, Mapping, Sequence
import enum
import hashlib
import re
from typing import Annotated, Self

import pydantic

from utility_driven_rag_agent.gathering.domain import briefs
from utility_driven_rag_agent.gathering.domain import budgets
from utility_driven_rag_agent.gathering.domain import mail

_SPACE = re.compile(r"\s+")
_NOT_NAME = re.compile(r"[^a-z0-9&' ]+")
_NOT_REFERENCE = re.compile(r"[^A-Z0-9]+")
# Compiler versions whose claim ids were made from the sentence without
# its signs and punctuation. See `claim_id`.
_SIGNLESS_ID_VERSIONS = frozenset(
    {"gemma-claims-1", "gemma-claims-2", "gemma-claims-3", "gemma-claims-4"}
)

# Units as mail writes them, and the unit each is stored as.
_UNITS: Mapping[str, str] = {
    "dth/d": "dth/d",
    "dth/day": "dth/d",
    "dt/d": "dth/d",
    "dth": "dth",
    "dt": "dth",
    "dts": "dth",
    "dekatherm": "dth",
    "dekatherms": "dth",
    "mmbtu/d": "mmbtu/d",
    "mmbtu": "mmbtu",
    "mcf": "mcf",
    "mdq": "mdq",
    "usd": "usd",
    "$": "usd",
}
# Units that measure the same kind of thing. An amount in one matches the
# same amount in another: 35,465 MDQ and 35,465 dth are one figure.
_FAMILY: Mapping[str, str] = {
    "dth/d": "gas",
    "dth": "gas",
    "mmbtu/d": "gas",
    "mmbtu": "gas",
    "mcf": "gas",
    "mdq": "gas",
    "usd": "money",
}

_NUMBER = r"\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?"
_UNIT_WORD = r"dth/day|dth/d|dt/d|dekatherms?|mmbtu/d|mmbtu|mcf|mdq|dth|dts|dt"
_AMOUNT_THEN_UNIT = re.compile(
    rf"(?<![\w.,/-])({_NUMBER})\s*({_UNIT_WORD})\b", re.IGNORECASE
)
_UNIT_THEN_AMOUNT = re.compile(
    rf"\b(mdq)\s*:?\s+({_NUMBER})(?![\w/-])", re.IGNORECASE
)
_MONEY = re.compile(rf"\$\s?({_NUMBER})(?![\w/-])")
_PHONE = re.compile(r"\b\d{3}[-.\s]\d{3}[-.\s]\d{4}\b")
# A reference: optional letters, then digit groups joined by hyphens.
_REFERENCE = re.compile(
    r"(?<![\w./$-])(?<!\d,)#?([A-Za-z]{0,3}-?\d+(?:-\d+)*)(?![\w/-]|[.,]\d)"
)
# A bare number this short is more often a year or a count than an id.
_BARE_REFERENCE_DIGITS = 5
_PARTED_REFERENCE_DIGITS = 4


class ClaimKind(enum.StrEnum):
    """What a claim records."""

    COMMITMENT = "commitment"
    # A request that carries a deadline or stays open until answered.
    REQUEST = "request"
    DECISION = "decision"
    # A figure, date, term or other fact about a deal or an account.
    STATE = "state"


class ClaimStatus(enum.StrEnum):
    """Whether a claim still holds, as seen at one cutoff."""

    ACTIVE = "active"
    SUPERSEDED = "superseded"
    CANCELLED = "cancelled"
    EXPIRED = "expired"


class Route(enum.StrEnum):
    """One way a claim can be linked to a trigger."""

    THREAD = "thread"
    ADDRESS = "address"
    PERSON = "person"
    ORGANIZATION = "organization"
    PROJECT = "project"
    CONTRACT = "contract"
    REFERENCE = "reference"
    QUANTITY = "quantity"


def canonical_name(text: str) -> str:
    """A person, organization or project name as it is stored.

    Lower case, punctuation dropped, spaces collapsed: "Boston Gas, Inc."
    and "boston gas inc" are one name.
    """
    return _SPACE.sub(" ", _NOT_NAME.sub(" ", text.lower())).strip()


def canonical_text(text: str) -> str:
    """The sentence of a claim as two claims are compared.

    Lower case with white space collapsed, and nothing else. Signs and
    punctuation stay, because in a claim they are part of the fact:
    "-$100" and "$100" are two amounts, and "1.5" is not "15".
    `canonical_name` is for names and drops all of that.
    """
    return " ".join(text.lower().split())


def canonical_address(text: str) -> str:
    """A mail address as it is stored: trimmed and lower case."""
    return text.strip().lower()


def canonical_reference(text: str) -> str:
    """A contract id or reference number as it is stored.

    Upper case, letters and digits only: "1250-08" and "125008" are one
    id, and so are "R-420-01" and "r42001".
    """
    return _NOT_REFERENCE.sub("", text.upper())


def canonical_amount(text: str) -> str:
    """A figure as it is stored: no separators, no trailing zeros."""
    plain = text.replace(",", "").strip()
    if "." in plain:
        plain = plain.rstrip("0").rstrip(".")
    return plain.lstrip("0") or "0"


class Quantity(pydantic.BaseModel, frozen=True):
    """An amount and its unit. The unit is empty when the mail gave none."""

    value: str
    unit: str = ""

    @pydantic.field_validator("value", mode="before")
    @classmethod
    def _value(cls, value: object) -> object:
        return canonical_amount(value) if isinstance(value, str) else value

    @pydantic.field_validator("unit", mode="before")
    @classmethod
    def _unit(cls, value: object) -> object:
        if not isinstance(value, str):
            return value
        unit = value.strip().lower()
        return _UNITS.get(unit, unit)

    def same_figure(self, other: Self) -> bool:
        """True for the same amount in units of one kind.

        A unit that is missing or unknown matches any unit.
        """
        if self.value != other.value:
            return False
        mine = _FAMILY.get(self.unit)
        theirs = _FAMILY.get(other.unit)
        return mine is None or theirs is None or mine == theirs


def _names(values: object) -> object:
    if not isinstance(values, (list, tuple)):
        return values
    cleaned = [
        canonical_name(value)
        for value in values  # pyright: ignore[reportUnknownVariableType]
        if isinstance(value, str)
    ]
    return tuple(dict.fromkeys(name for name in cleaned if name))


def _references(values: object) -> object:
    if not isinstance(values, (list, tuple)):
        return values
    cleaned = [
        canonical_reference(value)
        for value in values  # pyright: ignore[reportUnknownVariableType]
        if isinstance(value, str)
    ]
    return tuple(dict.fromkeys(found for found in cleaned if found))


def _addresses(values: object) -> object:
    if not isinstance(values, (list, tuple)):
        return values
    cleaned = [
        canonical_address(value)
        for value in values  # pyright: ignore[reportUnknownVariableType]
        if isinstance(value, str)
    ]
    return tuple(dict.fromkeys(found for found in cleaned if found))


class Keys(pydantic.BaseModel, frozen=True):
    """The exact values code filters on. Every one of them is optional.

    Values are stored in canonical form, so matching is plain equality.
    """

    thread_ids: tuple[str, ...] = ()
    addresses: tuple[str, ...] = ()
    people: tuple[str, ...] = ()
    organizations: tuple[str, ...] = ()
    projects: tuple[str, ...] = ()
    contract_ids: tuple[str, ...] = ()
    reference_numbers: tuple[str, ...] = ()
    quantities: tuple[Quantity, ...] = ()

    _clean_addresses = pydantic.field_validator("addresses", mode="before")(
        _addresses
    )
    _clean_names = pydantic.field_validator(
        "people", "organizations", "projects", mode="before"
    )(_names)
    _clean_references = pydantic.field_validator(
        "contract_ids", "reference_numbers", mode="before"
    )(_references)


class SourceSpan(pydantic.BaseModel, frozen=True):
    """Where in one message a claim comes from.

    `field` is "subject", "body" or "quoted". `quote` is the text from
    `start` up to `end` of that field, kept so the span can be checked.
    """

    message_id: str
    field: str
    start: int = pydantic.Field(ge=0)
    end: int = pydantic.Field(ge=0)
    quote: str


class Claim(pydantic.BaseModel, frozen=True):
    """One version of one fact from mail.

    A claim never changes. A correction is a new claim that names the one
    it replaces in `supersedes`, and a withdrawal names it in `cancels`.
    The link sits on the later claim, so it is invisible before that
    claim was observed.

    `observed_at` is when the mailbox learned the fact: for Enron, the
    sent time of the source mail. `valid_from` and `valid_to` say when
    the fact applies, which may be in the future.
    """

    claim_id: str
    mailbox: str
    access_scope: str
    kind: ClaimKind
    text: str
    label: briefs.Label
    observed_at: str
    valid_from: str | None = None
    valid_to: str | None = None
    sources: tuple[SourceSpan, ...]
    keys: Keys = Keys()
    supersedes: tuple[str, ...] = ()
    cancels: tuple[str, ...] = ()
    compiler_version: str


class Alias(pydantic.BaseModel, frozen=True):
    """Two names for one thing, learned from one message.

    Usable only at a cutoff after `observed_at`: before the mail that
    says "Keyspan (Boston Gas)", the two names are not known to be one.
    """

    route: Route
    alias: str
    canonical: str
    observed_at: str
    message_id: str


_UTC_SECOND = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ")


def utc_second(value: str) -> str:
    """Returns a time unchanged if it is written as the mail's times are.

    Times here are text like "2002-06-25T20:16:35Z" and are compared as
    text. That is only right when every time has this one form, so a
    cutoff in any other form is refused instead of compared wrongly.

    Raises:
        ValueError: The time is written another way.
    """
    if _UTC_SECOND.fullmatch(value) is None:
        raise ValueError(
            f"Time {value!r} is not of the form 2002-06-25T20:16:35Z."
        )
    return value


class SliceRequest(pydantic.BaseModel, frozen=True):
    """Everything the initial memory slice depends on."""

    mailbox: str
    access_scopes: tuple[str, ...]
    cutoff: Annotated[str, pydantic.AfterValidator(utc_second)]
    keys: Keys
    allowance_tokens: int = pydantic.Field(ge=0)
    compiler_version: str
    # Values that link nothing because they are on nearly every mail: the
    # mailbox owner's own address and name, and the owner's own company.
    ignored: Keys = Keys()


class SliceEntry(pydantic.BaseModel, frozen=True):
    """One claim of a slice, and why it is there."""

    claim: Claim
    routes: tuple[Route, ...]
    text: str
    tokens: int


class Slice(pydantic.BaseModel, frozen=True):
    """The ordered claims a run starts from.

    `matched_ids` lists every claim that passed the three filters, in
    order. `duplicate_ids` are the matched claims left out because an
    earlier one in that order says the same thing in the same words,
    for the same period.
    `entries` is the front of what remains that fits the allowance.
    `digest` covers the ordered entries, so two slices can be compared.
    """

    entries: tuple[SliceEntry, ...]
    matched_ids: tuple[str, ...]
    duplicate_ids: tuple[str, ...] = ()
    source_ids: tuple[str, ...]
    tokens: int
    digest: str


class Fate(enum.StrEnum):
    """What a slice holds of the claims of some mail."""

    IN_SLICE = "in_slice"
    # Matched, and an earlier claim in the same words took its place.
    REPEAT = "left_out_as_a_repeat"
    # Matched, and the allowance ended before it: a loss of selection.
    CUT = "matched_and_cut_by_the_allowance"
    # A claim holds at the cutoff, and shares no key with the trigger:
    # a loss of matching.
    NOT_MATCHED = "holds_and_not_matched"
    # No claim holds at the cutoff, so none was matched at all. These
    # are the rules of memory at work, not a miss of the keys.
    SUPERSEDED = "superseded_before_the_cutoff"
    CANCELLED = "cancelled_before_the_cutoff"
    EXPIRED = "expired_before_the_cutoff"
    # The compiler kept no claim from this mail: a loss of extraction.
    NO_CLAIM = "no_claim"


_NO_LONGER_HOLDS = (
    (ClaimStatus.SUPERSEDED, Fate.SUPERSEDED),
    (ClaimStatus.CANCELLED, Fate.CANCELLED),
    (ClaimStatus.EXPIRED, Fate.EXPIRED),
)


def fate(
    found: Slice,
    visible: Iterable[Claim],
    message_ids: Iterable[str],
    status: Mapping[str, ClaimStatus],
) -> tuple[Fate, int | None]:
    """What became of the claims of some mail when a slice was picked.

    One claim in the slice is enough: the best outcome over the mail's
    claims counts. It says that a claim from the mail is there, not
    that the sentence a case needs is.

    Only a claim that holds at the cutoff is matched against the
    trigger. A claim that was replaced, withdrawn or has run out is
    gone before that, so its absence says nothing about the keys: it
    is told apart from a claim that holds and was not matched.

    Args:
        found: The slice.
        visible: The claims it was picked from.
        message_ids: The mail asked about. Any one of them will do.
        status: Whether each claim holds at the cutoff, as `statuses`
            gives it. A claim it does not name does not exist at the
            cutoff and is not counted.

    Returns:
        The fate, and the place in the matched order of the claim that
        decides it (1 is first). None when no claim matched.
    """
    wanted = set(message_ids)
    mine = {
        claim.claim_id
        for claim in visible
        if claim.claim_id in status
        and any(span.message_id in wanted for span in claim.sources)
    }
    if not mine:
        return Fate.NO_CLAIM, None
    places = {
        one: place
        for place, one in enumerate(found.matched_ids, start=1)
        if one in mine
    }
    if not places:
        states = {status[one] for one in mine}
        if ClaimStatus.ACTIVE in states:
            return Fate.NOT_MATCHED, None
        for state, told in _NO_LONGER_HOLDS:
            if state in states:
                return told, None
        return Fate.NOT_MATCHED, None
    kept = [
        entry.claim.claim_id
        for entry in found.entries
        if entry.claim.claim_id in mine
    ]
    if kept:
        return Fate.IN_SLICE, places[kept[0]]
    cut = [one for one in places if one not in found.duplicate_ids]
    if cut:
        return Fate.CUT, places[cut[0]]
    return Fate.REPEAT, min(places.values())


def claim_id(
    *,
    mailbox: str,
    kind: ClaimKind,
    text: str,
    source_ids: Iterable[str],
    compiler_version: str,
) -> str:
    """The stable id of a claim: the same fact always gets the same id.

    The sentence goes in as `canonical_text` makes it, with its signs.
    Up to `gemma-claims-4` it went in as a name, so "$100" and "-$100"
    from one mail had one id and the second claim was dropped. Ids of
    those versions are still made the old way: what was stored under
    them keeps checking against its content.
    """
    words = (
        canonical_name(text)
        if compiler_version in _SIGNLESS_ID_VERSIONS
        else canonical_text(text)
    )
    parts = [
        mailbox,
        compiler_version,
        kind.value,
        words,
        *sorted(source_ids),
    ]
    digest = hashlib.sha256("\x1f".join(parts).encode()).hexdigest()
    return f"c-{digest[:12]}"


def source_hash(message: mail.Message) -> str:
    """A fingerprint of everything in a message a compiler reads.

    Compiled work is kept under this hash and the compiler version, so a
    message is compiled again only when one of the two changes.
    """
    parts = [
        message.id,
        message.thread_id,
        message.sent_at,
        message.sender,
        "\x1e".join(message.to),
        "\x1e".join(message.cc),
        message.subject,
        message.body,
        message.quoted,
    ]
    return hashlib.sha256("\x1f".join(parts).encode()).hexdigest()


def keys_from_text(text: str) -> Keys:
    """The reference numbers and quantities written in a text.

    Plain pattern matching, no model. A figure with a unit, or after a
    dollar sign, is a quantity. A run of digits long enough to be an id,
    with optional letters and hyphens, is a reference number. Phone
    numbers and the digits of a quantity are left out.
    """
    quantities: list[Quantity] = []
    taken: list[tuple[int, int]] = []
    for match in _AMOUNT_THEN_UNIT.finditer(text):
        quantities.append(Quantity(value=match[1], unit=match[2]))
        taken.append(match.span())
    for match in _UNIT_THEN_AMOUNT.finditer(text):
        quantities.append(Quantity(value=match[2], unit=match[1]))
        taken.append(match.span())
    for match in _MONEY.finditer(text):
        quantities.append(Quantity(value=match[1], unit="usd"))
        taken.append(match.span())
    taken += [match.span() for match in _PHONE.finditer(text)]
    references: list[str] = []
    for match in _REFERENCE.finditer(text):
        start, end = match.span(1)
        if any(start < stop and begin < end for begin, stop in taken):
            continue
        found = match[1]
        digits = sum(1 for letter in found if letter.isdigit())
        parted = "-" in found or found[0].isalpha()
        needed = _PARTED_REFERENCE_DIGITS if parted else _BARE_REFERENCE_DIGITS
        if digits >= needed:
            references.append(found)
    return Keys(
        reference_numbers=tuple(references),
        quantities=tuple(dict.fromkeys(quantities)),
    )


class Vocabulary(pydantic.BaseModel, frozen=True):
    """The names memory knows at one cutoff, by route.

    Built from eligible claims and aliases only, so a name first seen
    after the cutoff cannot link a trigger to anything.
    """

    people: frozenset[str] = frozenset()
    organizations: frozenset[str] = frozenset()
    projects: frozenset[str] = frozenset()


def vocabulary(
    claims: Iterable[Claim], aliases: Iterable[Alias], cutoff: str
) -> Vocabulary:
    """Collects the names of claims and aliases observed before a cutoff."""
    found: dict[Route, set[str]] = {
        Route.PERSON: set(),
        Route.ORGANIZATION: set(),
        Route.PROJECT: set(),
    }
    for claim in claims:
        if claim.observed_at < cutoff:
            found[Route.PERSON].update(claim.keys.people)
            found[Route.ORGANIZATION].update(claim.keys.organizations)
            found[Route.PROJECT].update(claim.keys.projects)
    for alias in aliases:
        if alias.observed_at < cutoff and alias.route in found:
            found[alias.route].add(canonical_name(alias.alias))
            found[alias.route].add(canonical_name(alias.canonical))
    return Vocabulary(
        people=frozenset(found[Route.PERSON]),
        organizations=frozenset(found[Route.ORGANIZATION]),
        projects=frozenset(found[Route.PROJECT]),
    )


def _mentioned(text: str, names: frozenset[str]) -> tuple[str, ...]:
    padded = f" {canonical_name(text)} "
    return tuple(sorted(name for name in names if f" {name} " in padded))


def trigger_keys(message: mail.Message, known: Vocabulary) -> Keys:
    """The keys of a trigger message, found by code alone.

    Thread and addresses come from the message's own fields. Reference
    numbers and quantities come from its subject and new text by pattern.
    People, organizations and projects are the known names that occur in
    that text.
    """
    text = f"{message.subject}\n{message.body}"
    written = keys_from_text(text)
    return Keys(
        thread_ids=(message.thread_id,),
        addresses=(message.sender, *message.to, *message.cc),
        people=_mentioned(text, known.people),
        organizations=_mentioned(text, known.organizations),
        projects=_mentioned(text, known.projects),
        reference_numbers=written.reference_numbers,
        quantities=written.quantities,
    )


class _Resolver:
    """Maps every name to one representative of the names it equals."""

    def __init__(self, aliases: Iterable[Alias], cutoff: str) -> None:
        self._parent: dict[tuple[Route, str], tuple[Route, str]] = {}
        for alias in sorted(
            aliases, key=lambda a: (a.observed_at, a.message_id, a.alias)
        ):
            if alias.observed_at >= cutoff:
                continue
            clean = (
                canonical_reference
                if alias.route in (Route.CONTRACT, Route.REFERENCE)
                else canonical_name
            )
            self._join(
                (alias.route, clean(alias.alias)),
                (alias.route, clean(alias.canonical)),
            )

    def _root(self, key: tuple[Route, str]) -> tuple[Route, str]:
        while key in self._parent:
            key = self._parent[key]
        return key

    def _join(self, one: tuple[Route, str], other: tuple[Route, str]) -> None:
        first, second = self._root(one), self._root(other)
        if first != second:
            low, high = sorted((first, second))
            self._parent[high] = low

    def all(self, route: Route, values: Iterable[str]) -> frozenset[str]:
        return frozenset(self._root((route, value))[1] for value in values)


def _routes(
    trigger: Keys, claim: Keys, resolve: _Resolver, ignored: Keys
) -> tuple[Route, ...]:
    """The routes by which a claim's keys meet a trigger's keys."""
    found: list[Route] = []

    def shared(
        route: Route,
        mine: Sequence[str],
        theirs: Sequence[str],
        never: Sequence[str] = (),
    ) -> None:
        common = resolve.all(route, mine) & resolve.all(route, theirs)
        if common - resolve.all(route, never):
            found.append(route)

    if set(trigger.thread_ids) & set(claim.thread_ids):
        found.append(Route.THREAD)
    addresses = set(trigger.addresses) & set(claim.addresses)
    if addresses - set(ignored.addresses):
        found.append(Route.ADDRESS)
    shared(Route.PERSON, trigger.people, claim.people, ignored.people)
    shared(
        Route.ORGANIZATION,
        trigger.organizations,
        claim.organizations,
        ignored.organizations,
    )
    shared(Route.PROJECT, trigger.projects, claim.projects, ignored.projects)
    # A trigger's ids are found by pattern, so it cannot tell a contract
    # id from another reference. Both are tried against both.
    written = (*trigger.contract_ids, *trigger.reference_numbers)
    shared(Route.CONTRACT, written, claim.contract_ids)
    shared(Route.REFERENCE, written, claim.reference_numbers)
    if any(
        mine.same_figure(theirs)
        for mine in trigger.quantities
        for theirs in claim.quantities
    ):
        found.append(Route.QUANTITY)
    return tuple(found)


def statuses(
    claims: Iterable[Claim],
    *,
    mailbox: str,
    access_scopes: Sequence[str],
    cutoff: str,
) -> dict[str, ClaimStatus]:
    """The status of every eligible claim, as seen at the cutoff.

    A claim that is not eligible is left out: at this cutoff it does not
    exist, and neither do the links it carries.
    """
    eligible = [
        claim
        for claim in claims
        if claim.mailbox == mailbox
        and claim.access_scope in access_scopes
        and claim.observed_at < cutoff
    ]
    superseded = {old for claim in eligible for old in claim.supersedes}
    cancelled = {old for claim in eligible for old in claim.cancels}
    found: dict[str, ClaimStatus] = {}
    for claim in eligible:
        if claim.claim_id in cancelled:
            status = ClaimStatus.CANCELLED
        elif claim.claim_id in superseded:
            status = ClaimStatus.SUPERSEDED
        elif claim.valid_to is not None and claim.valid_to < cutoff:
            status = ClaimStatus.EXPIRED
        else:
            status = ClaimStatus.ACTIVE
        found[claim.claim_id] = status
    return found


def render(claim: Claim) -> str:
    """One claim as the text a model reads. Token counts use this."""
    sources = ", ".join(
        dict.fromkeys(span.message_id for span in claim.sources)
    )
    validity = ""
    if claim.valid_from or claim.valid_to:
        validity = (
            f" valid {claim.valid_from or '...'} to {claim.valid_to or '...'}."
        )
    return (
        f"[{claim.kind.value}, {claim.label.value}, "
        f"known since {claim.observed_at[:10]}] {claim.text}{validity} "
        f"(from {sources})"
    )


def matching(
    request: SliceRequest, claims: Iterable[Claim], aliases: Iterable[Alias]
) -> list[tuple[Claim, tuple[Route, ...]]]:
    """Every claim that is eligible, still holds and matches, in order.

    Most matching routes first, then newest, then by id. Nothing is left
    out as a repeat and the allowance is not applied: this is the whole
    answer to "what does memory hold about these keys".

    Args:
        request: The mailbox, scopes, cutoff, trigger keys and compiler
            version. The allowance is not used.
        claims: Every stored claim. Later and foreign ones are filtered
            out here, so passing too many is safe.
        aliases: Every stored alias. Later ones are ignored.

    Returns:
        Each matching claim with the routes it matched on.
    """
    pool = {
        claim.claim_id: claim
        for claim in claims
        if claim.compiler_version == request.compiler_version
    }
    status = statuses(
        pool.values(),
        mailbox=request.mailbox,
        access_scopes=request.access_scopes,
        cutoff=request.cutoff,
    )
    resolve = _Resolver(aliases, request.cutoff)
    matched: list[tuple[Claim, tuple[Route, ...]]] = []
    for found_id, found_status in status.items():
        if found_status is not ClaimStatus.ACTIVE:
            continue
        claim = pool[found_id]
        routes = _routes(request.keys, claim.keys, resolve, request.ignored)
        if routes:
            matched.append((claim, routes))
    # Three stable sorts, least important first.
    matched.sort(key=lambda pair: pair[0].claim_id)
    matched.sort(key=lambda pair: pair[0].observed_at, reverse=True)
    matched.sort(key=lambda pair: len(pair[1]), reverse=True)
    return matched


def select_slice(
    request: SliceRequest, claims: Iterable[Claim], aliases: Iterable[Alias]
) -> Slice:
    """Picks the initial memory slice for one event.

    Args:
        request: The mailbox, scopes, cutoff, trigger keys, allowance and
            compiler version.
        claims: Every stored claim. Later and foreign ones are filtered
            out here, so passing too many is safe.
        aliases: Every stored alias. Later ones are ignored.

    Returns:
        The claims `matching` finds, cut to the allowance. A claim of the
        same kind, the same words and the same validity as one before it
        in that order is left out: it would spend allowance on a repeat.
        The same words means the same signs too: "$100" and "-$100" are
        two amounts, and both stay.
        Claims that word one fact differently both stay, because code
        cannot tell a rewording from a second fact.
    """
    matched = matching(request, claims, aliases)
    unique: list[tuple[Claim, tuple[Route, ...]]] = []
    duplicates: list[str] = []
    said: set[tuple[ClaimKind, str, str | None, str | None]] = set()
    for claim, routes in matched:
        words = (
            claim.kind,
            canonical_text(claim.text),
            claim.valid_from,
            claim.valid_to,
        )
        if words in said:
            duplicates.append(claim.claim_id)
        else:
            said.add(words)
            unique.append((claim, routes))

    entries: list[SliceEntry] = []
    used = 0
    for claim, routes in unique:
        text = render(claim)
        tokens = budgets.estimate_tokens(text)
        if used + tokens > request.allowance_tokens:
            break
        entries.append(
            SliceEntry(claim=claim, routes=routes, text=text, tokens=tokens)
        )
        used += tokens
    kept = "\x1f".join(
        f"{entry.claim.claim_id}:{','.join(entry.routes)}" for entry in entries
    )
    return Slice(
        entries=tuple(entries),
        matched_ids=tuple(claim.claim_id for claim, _ in matched),
        duplicate_ids=tuple(duplicates),
        source_ids=tuple(
            dict.fromkeys(
                span.message_id
                for entry in entries
                for span in entry.claim.sources
            )
        ),
        tokens=used,
        digest=hashlib.sha256(kept.encode()).hexdigest(),
    )
