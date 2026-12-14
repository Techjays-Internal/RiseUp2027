"""What the controller of arms C to G plans and decides, and its advice.

The controller is a model. It reads the trigger and the memory slice and
says what is still missing and what to look up (`Plan`). In arms D to G
it reads what each lookup found and says what to keep and what to do
next (`Decision`). Code checks what it asks for and holds the ceilings.
It never decides for it (ADR 1217-1914).

In arms E to G the controller is shown one number per planned lookup
(ADR 1217-2006):

    sum over the needs i of  q_i x L_i x (1 - c_i) x p_i(lookup)

q is how likely the need matters, L what a miss costs, c how far the
kept mail covers it, p the chance that the lookup finds it. The number
is advice. No rule here drops a lookup or stops a run because of it.

The arms differ only in where q comes from: the controller's own plan
(E), a decision model asked once before the search (F), or a seeded
random source (G). L and the low, medium and high of p are the frozen
numbers of `scoring.ScoringConfig`.

Everything here is pure: no clock, no random numbers, no model.
"""

from collections.abc import Mapping, Sequence
import enum
import hashlib
import re

import pydantic

from utility_driven_rag_agent.gathering.domain import needs

# What a plan or a decision may hold at most. More is cut, and noted.
KNOWN_ITEMS = 5
GAP_ITEMS = 5
QUERY_CHARS = 300
LINE_CHARS = 300
SITUATION_CHARS = 600
NEEDS_PER_LOOKUP = 2


class Chance(pydantic.BaseModel, frozen=True):
    """One need a lookup serves, and how likely the lookup finds it."""

    need: needs.NeedKind = pydantic.Field(
        description=(
            "commitments, requests, state, tone or background: the need "
            "this lookup serves."
        )
    )
    chance: needs.Level = pydantic.Field(
        description=(
            "How likely the lookup finds what that need asks for: low, "
            "medium or high."
        )
    )


class Lookup(pydantic.BaseModel, frozen=True):
    """One search of earlier mail the controller asks for."""

    query: str = pydantic.Field(
        description=(
            "What to search earlier mail for: names, companies, contract "
            "numbers, amounts and dates exactly as written, with a few "
            "words on the subject."
        )
    )
    purpose: str = pydantic.Field(
        description="One sentence: what this lookup should find."
    )
    resolves: list[Chance] = pydantic.Field(
        description=(
            "The one or two needs this lookup serves, each with the "
            "chance that it finds what the need asks for."
        )
    )


class Plan(pydantic.BaseModel, frozen=True):
    """The controller's reading of a trigger, made before any search.

    The five needs are fixed fields and not a list, so the model always
    answers for all of them. The model fills in a `PlanReply`. This is
    the form a run checks, fingerprints, runs and records.
    """

    situation: str = pydantic.Field(description="One sentence.")
    commitments: needs.Level = pydantic.Field(
        description=(
            "How likely handling the trigger depends on earlier promises "
            "or agreements, by the mailbox owner or to them: none, low, "
            "medium or high."
        )
    )
    requests: needs.Level = pydantic.Field(
        description=(
            "How likely it depends on earlier open requests or deadlines."
        )
    )
    state: needs.Level = pydantic.Field(
        description=(
            "How likely it depends on earlier figures, dates, terms or "
            "decisions about the same deal, contract or account."
        )
    )
    tone: needs.Level = pydantic.Field(
        description="How likely the history with this person changes a reply."
    )
    background: needs.Level = pydantic.Field(
        description="How likely general background is all that is missing."
    )
    known: list[str] = pydantic.Field(
        description=(
            "What the trigger and the notes from memory already say that "
            "matters here. One short sentence each, at most five."
        )
    )
    gaps: list[str] = pydantic.Field(
        description=(
            "What must still be found in earlier mail before the trigger "
            "can be handled. One short sentence each. Empty when nothing "
            "is missing."
        )
    )
    lookups: list[Lookup] = pydantic.Field(
        description=(
            "The lookups to run, the most useful first, at most four. "
            "Empty when nothing must be looked up."
        )
    )

    def levels(self) -> dict[needs.NeedKind, needs.Level]:
        """What the plan says of each need, in the fixed order."""
        return {
            needs.NeedKind.COMMITMENTS: self.commitments,
            needs.NeedKind.REQUESTS: self.requests,
            needs.NeedKind.STATE: self.state,
            needs.NeedKind.TONE: self.tone,
            needs.NeedKind.BACKGROUND: self.background,
        }


class Missing(pydantic.BaseModel, frozen=True):
    """One thing the controller says is missing, and the search for it.

    The model names what is missing and gives its search in one item,
    so that nothing is called missing and then not looked up by
    oversight. Every field is required: the local model left out what
    it was allowed to leave out, the query included.
    """

    missing: str = pydantic.Field(
        description=(
            "One sentence: what must still be found in earlier mail "
            "before the trigger can be handled."
        )
    )
    query: str = pydantic.Field(
        description=(
            "The search of earlier mail that would find it: names, "
            "companies, contract numbers, amounts and dates exactly as "
            "written, with a few words on the subject."
        )
    )
    resolves: list[Chance] = pydantic.Field(
        description=(
            "The one or two needs this search serves, each with the "
            "chance that it finds what the need asks for."
        )
    )


class PlanReply(pydantic.BaseModel, frozen=True):
    """The plan as the model fills it in: each missing thing with its search.

    `plan` turns it into the `Plan` a run records and runs.
    """

    situation: str = pydantic.Field(description="One sentence.")
    commitments: needs.Level = pydantic.Field(
        description=(
            "How likely handling the trigger depends on earlier promises "
            "or agreements, by the mailbox owner or to them: none, low, "
            "medium or high."
        )
    )
    requests: needs.Level = pydantic.Field(
        description=(
            "How likely it depends on earlier open requests or deadlines."
        )
    )
    state: needs.Level = pydantic.Field(
        description=(
            "How likely it depends on earlier figures, dates, terms or "
            "decisions about the same deal, contract or account."
        )
    )
    tone: needs.Level = pydantic.Field(
        description="How likely the history with this person changes a reply."
    )
    background: needs.Level = pydantic.Field(
        description="How likely general background is all that is missing."
    )
    known: list[str] = pydantic.Field(
        description=(
            "What the trigger and the notes from memory already say that "
            "matters here. One short sentence each, at most five."
        )
    )
    gaps: list[Missing] = pydantic.Field(
        description=(
            "What must still be found in earlier mail, the most important "
            "first, each with the search that would find it. At most "
            "four. Empty when nothing is missing."
        )
    )

    def plan(self) -> Plan:
        """The plan in the form a run records: gaps and lookups apart."""
        return Plan(
            situation=self.situation,
            commitments=self.commitments,
            requests=self.requests,
            state=self.state,
            tone=self.tone,
            background=self.background,
            known=self.known,
            gaps=[one.missing for one in self.gaps],
            lookups=[
                Lookup(
                    query=one.query,
                    purpose=one.missing,
                    resolves=one.resolves,
                )
                for one in self.gaps
            ],
        )


class Step(enum.StrEnum):
    """What the controller does after a lookup."""

    # Run one of the lookups of the plan that has not run yet.
    PLANNED = "planned"
    # Run a lookup that is not in the plan.
    NEW = "new"
    # Look nothing more up: the brief is written from what was kept.
    STOP = "stop"


class Support(pydantic.BaseModel, frozen=True):
    """What the mail kept from one lookup gives one need."""

    need: needs.NeedKind = pydantic.Field(
        description="commitments, requests, state, tone or background."
    )
    level: needs.Level = pydantic.Field(
        description=(
            "How well the mail you keep answers this need: none, low, "
            "medium or high."
        )
    )
    contradicts: bool = pydantic.Field(
        default=False,
        description=(
            "True when the mail contradicts what was known or other "
            "mail on this need."
        ),
    )


class Decision(pydantic.BaseModel, frozen=True):
    """What the controller says after reading what one lookup found.

    The model fills in a `DecisionReply`. This is the form a run
    checks, carries out and records.
    """

    keep: list[str] = pydantic.Field(
        description=(
            "The ids of the mail to keep for the brief, the most "
            "important first. Only ids of the mail shown for this "
            "lookup. Empty when none of it helps."
        )
    )
    support: list[Support] = pydantic.Field(
        description=(
            "For each need the kept mail says something about: how well "
            "it answers the need. Leave a need out when the mail says "
            "nothing about it."
        )
    )
    contradictions: list[str] = pydantic.Field(
        description=(
            "Where the kept mail contradicts what was known or other "
            "mail. One sentence each. Empty when nothing does."
        )
    )
    unanswered: list[str] = pydantic.Field(
        description=(
            "What is still not answered. One sentence each. Empty when "
            "nothing is open."
        )
    )
    step: Step = pydantic.Field(
        description=(
            "planned: run a lookup of the plan that has not run. new: "
            "run another lookup in its place. stop: look nothing more up."
        )
    )
    planned: int | None = pydantic.Field(
        default=None,
        description=(
            "For step planned: the number of the planned lookup to run, "
            "as listed. Otherwise null."
        ),
    )
    new: Lookup | None = pydantic.Field(
        default=None,
        description="For step new: the lookup to run. Otherwise null.",
    )
    reason: str = pydantic.Field(description="One sentence: why this step.")


STOP_OPTION = "stop"
NEW_OPTION = "new"
_LOOKUP_OPTION = re.compile(r"lookup\s*(\d+)")


def lookup_option(number: int) -> str:
    """How the step "run planned lookup `number`" is written."""
    return f"lookup {number}"


def options(
    open_numbers: Sequence[int], *, may_look_up: bool
) -> tuple[str, ...]:
    """The next steps the controller can choose from at one decision.

    Exactly what can be carried out: each planned lookup that is still
    open, a new search, and a stop. Only a stop when a ceiling allows
    no further lookup.

    Args:
        open_numbers: The numbers of the planned lookups not yet run.
        may_look_up: False when a ceiling allows no further lookup.
    """
    if not may_look_up:
        return (STOP_OPTION,)
    return (
        *(lookup_option(one) for one in open_numbers),
        NEW_OPTION,
        STOP_OPTION,
    )


def chosen(option: str) -> tuple[Step, int | None]:
    """The step an option stands for, and the planned lookup it names."""
    text = option.strip().casefold()
    if text == STOP_OPTION:
        return Step.STOP, None
    if text == NEW_OPTION:
        return Step.NEW, None
    named = _LOOKUP_OPTION.fullmatch(text)
    # Anything else is read as "go on with the plan": `check_decision`
    # then takes the next open lookup, or stops, and says so.
    return Step.PLANNED, int(named.group(1)) if named else None


class DecisionReply(pydantic.BaseModel, frozen=True):
    """A decision as the model fills it in.

    The next step is one field with one value out of the steps that
    are possible at this decision (`options`). Two earlier forms did
    not work with the local model. With the lookup number as a field
    it could leave empty, it chose a planned lookup and never said
    which. With that number required, it filled it in at every
    decision and never chose to stop. `decision` turns the reply into
    the `Decision` a run checks and records.
    """

    keep: list[str] = pydantic.Field(
        description=(
            "The ids of the mail to keep for the brief, the most "
            "important first. Only ids of the mail shown for this "
            "lookup. Empty when none of it helps."
        )
    )
    support: list[Support] = pydantic.Field(
        description=(
            "For each need the kept mail says something about: how well "
            "it answers the need. Leave a need out when the mail says "
            "nothing about it."
        )
    )
    contradictions: list[str] = pydantic.Field(
        description=(
            "Where the kept mail contradicts what was known or other "
            "mail. One sentence each. Empty when nothing does."
        )
    )
    unanswered: list[str] = pydantic.Field(
        description=(
            "What is still not answered. One sentence each. Empty when "
            "nothing is open."
        )
    )
    reason: str = pydantic.Field(
        description="One sentence: what you do next and why."
    )
    next: str = pydantic.Field(
        description=(
            "The next step: one of the steps listed under NEXT STEP, "
            "exactly as written there."
        )
    )
    new_query: str = pydantic.Field(
        description=(
            'Only when the next step is "new": the search of earlier '
            "mail to run: names, companies, contract numbers, amounts "
            "and dates exactly as written, with a few words on the "
            "subject. Otherwise empty."
        )
    )
    new_resolves: list[Chance] = pydantic.Field(
        description=(
            'Only when the next step is "new": the one or two needs the '
            "search serves, each with the chance that it finds what the "
            "need asks for. Otherwise empty."
        )
    )

    def decision(self) -> Decision:
        """The decision in the form a run checks and records."""
        step, planned = chosen(self.next)
        new = (
            Lookup(
                query=self.new_query,
                purpose=self.reason,
                resolves=self.new_resolves,
            )
            if step is Step.NEW
            else None
        )
        return Decision(
            keep=self.keep,
            support=self.support,
            contradictions=self.contradictions,
            unanswered=self.unanswered,
            step=step,
            planned=planned,
            new=new,
            reason=self.reason,
        )


def _line(text: str, limit: int = LINE_CHARS) -> str:
    return " ".join(text.split())[:limit]


def _lookup(lookup: Lookup) -> Lookup | None:
    """A lookup as code will run it, or None when it asks for nothing."""
    query = _line(lookup.query, QUERY_CHARS)
    if not query:
        return None
    seen: dict[needs.NeedKind, Chance] = {}
    for one in lookup.resolves:
        # A lookup that cannot find a need does not serve it.
        if one.chance is not needs.Level.NONE:
            seen.setdefault(one.need, one)
    return Lookup(
        query=query,
        purpose=_line(lookup.purpose),
        resolves=list(seen.values())[:NEEDS_PER_LOOKUP],
    )


def _same(lookup: Lookup) -> str:
    """What makes two lookups the same search."""
    return lookup.query.casefold()


def check_plan(plan: Plan, *, lookups: int) -> tuple[Plan, tuple[str, ...]]:
    """The plan as it will be run, and what code changed in it.

    Code does not judge the plan. It holds it to the limits: one line
    per item, no empty or repeated query, no more lookups than a run
    may make.

    Args:
        plan: The plan as the model gave it.
        lookups: The most lookups a run may make.

    Returns:
        The checked plan and one note per change.
    """
    notes: list[str] = []
    kept: list[Lookup] = []
    queries: set[str] = set()
    for number, asked in enumerate(plan.lookups, start=1):
        cleaned = _lookup(asked)
        if cleaned is None:
            notes.append(f"lookup {number} had no query and was left out")
            continue
        if _same(cleaned) in queries:
            notes.append(f"lookup {number} repeats a query and was left out")
            continue
        queries.add(_same(cleaned))
        kept.append(cleaned)
    if len(kept) > lookups:
        notes.append(
            f"{len(kept)} lookups planned, {lookups} allowed: the last "
            f"{len(kept) - lookups} were left out"
        )
        kept = kept[:lookups]
    known = [_line(one) for one in plan.known if one.strip()]
    gaps = [_line(one) for one in plan.gaps if one.strip()]
    if len(known) > KNOWN_ITEMS or len(gaps) > GAP_ITEMS:
        notes.append("more known facts or gaps than are kept: the rest cut")
    return (
        plan.model_copy(
            update={
                "situation": _line(plan.situation, SITUATION_CHARS),
                "known": known[:KNOWN_ITEMS],
                "gaps": gaps[:GAP_ITEMS],
                "lookups": kept,
            }
        ),
        tuple(notes),
    )


def fingerprint(plan: Plan) -> str:
    """A fingerprint of a plan, to show later that it did not change."""
    return hashlib.sha256(plan.model_dump_json().encode("utf-8")).hexdigest()


def _named(written: str, shown: Sequence[str]) -> str | None:
    """The shown mail a kept entry names, or None when it names none.

    The local model often writes an id with the word before it, as the
    mail's heading has it ("MESSAGE m-1f"). That names the mail as
    surely as the bare id does. An entry that holds no shown id, or
    more than one, names nothing.
    """
    written = written.strip()
    if written in shown:
        return written
    words = set(written.replace(",", " ").split())
    hits = [one for one in shown if one in words]
    return hits[0] if len(hits) == 1 else None


def check_decision(
    decision: Decision,
    *,
    candidates: Sequence[str],
    remaining: Sequence[int],
    ran: Sequence[Lookup] = (),
    may_look_up: bool = True,
    open_lookups: Mapping[int, Lookup] | None = None,
) -> tuple[Decision, tuple[str, ...]]:
    """The decision as it will be carried out, and what code changed.

    Args:
        decision: The decision as the model gave it.
        candidates: The ids of the mail the lookup showed.
        remaining: The numbers of the planned lookups not yet run.
        ran: The lookups that ran already. A new one that repeats one
            of them would find the same mail again.
        may_look_up: False when a ceiling allows no further lookup.
        open_lookups: The planned lookups not yet run, by number. A
            new one that is the same search as one of them is that
            planned lookup: run as new, the planned one would stay
            open and the same search would run twice.

    Returns:
        The checked decision and one note per change. A kept id that
        was not shown is dropped: the controller cannot bring in mail
        that no lookup found. Support is dropped when no mail is kept:
        nothing was read that could support a need. A step that cannot
        be taken becomes the nearest one that can: the first planned
        lookup left, or a stop.
    """
    notes: list[str] = []
    named = [(one, _named(one, candidates)) for one in decision.keep]
    keep = list(dict.fromkeys(found for _, found in named if found))
    unknown = [one for one, found in named if found is None]
    if unknown:
        notes.append(
            "kept ids that this lookup did not show were dropped: "
            + ", ".join(dict.fromkeys(unknown))
        )
    step, planned, new = decision.step, decision.planned, decision.new
    if step is not Step.STOP and not may_look_up:
        notes.append(
            f"step {step.value} asked for, and no further lookup is "
            "allowed: taken as stop"
        )
        step = Step.STOP
    if step is Step.NEW:
        new = _lookup(new) if new is not None else None
        if new is None:
            notes.append("step new without a lookup: taken as planned")
            step = Step.PLANNED
            planned = None
        elif _same(new) in {_same(one) for one in ran}:
            notes.append(
                "the new lookup repeats one that ran: taken as planned"
            )
            step = Step.PLANNED
            planned = None
        else:
            twins = [
                number
                for number, one in sorted((open_lookups or {}).items())
                if number in remaining and _same(one) == _same(new)
            ]
            if twins:
                notes.append(
                    f"the new lookup is planned lookup {twins[0]}: taken "
                    "as that one"
                )
                step = Step.PLANNED
                planned = twins[0]
    if step is Step.PLANNED and planned not in remaining:
        if remaining:
            notes.append(
                f"planned lookup {planned} is not open: lookup "
                f"{remaining[0]} is next"
            )
            planned = remaining[0]
        else:
            notes.append("no planned lookup is open: taken as stop")
            step = Step.STOP
    seen: dict[needs.NeedKind, Support] = {}
    for one in decision.support:
        seen.setdefault(one.need, one)
    if seen and not keep:
        # Support is a statement about mail that was read and kept.
        # With none kept, it would cover a need with nothing.
        notes.append(
            "support named and no mail kept: dropped ("
            + ", ".join(
                f"{one.need.value} {one.level.value}" for one in seen.values()
            )
            + ")"
        )
        seen = {}
    return (
        Decision(
            keep=keep,
            support=list(seen.values()),
            contradictions=[_line(one) for one in decision.contradictions],
            unanswered=[_line(one) for one in decision.unanswered],
            step=step,
            planned=planned if step is Step.PLANNED else None,
            new=new if step is Step.NEW else None,
            reason=_line(decision.reason),
        ),
        tuple(notes),
    )


# --- The advice of arms E to G ---------------------------------------------


def states(
    likelihood: Mapping[needs.NeedKind, float],
    miss_cost: Mapping[needs.NeedKind, float],
) -> tuple[needs.NeedState, ...]:
    """The five needs at the start of a run: nothing covered yet."""
    return tuple(
        needs.NeedState(
            kind=kind,
            likelihood=likelihood[kind],
            miss_cost=miss_cost[kind],
            coverage=0.0,
            queries=[],
        )
        for kind in needs.NeedKind
    )


class Term(pydantic.BaseModel, frozen=True):
    """One need's part of a lookup's priority: q x L x (1 - c) x p."""

    need: needs.NeedKind
    likelihood: float
    miss_cost: float
    coverage: float
    chance: float
    value: float


class Priority(pydantic.BaseModel, frozen=True):
    """The advisory number of one lookup, with its parts."""

    value: float
    terms: tuple[Term, ...]


def priority(
    lookup: Lookup,
    now: Sequence[needs.NeedState],
    level_likelihood: Mapping[needs.Level, float],
) -> Priority:
    """What a lookup might resolve: the sum of q x L x (1 - c) x p.

    Args:
        lookup: The lookup, with the needs it serves and their chances.
        now: The five needs as they stand.
        level_likelihood: What low, medium and high mean as numbers.

    Returns:
        The sum and its terms. A need the lookup does not serve has
        p = 0 and no term.
    """
    by_need = {state.kind: state for state in now}
    terms: list[Term] = []
    for one in lookup.resolves:
        state = by_need[one.need]
        chance = level_likelihood[one.chance]
        terms.append(
            Term(
                need=one.need,
                likelihood=state.likelihood,
                miss_cost=state.miss_cost,
                coverage=state.coverage,
                chance=chance,
                value=state.likelihood
                * state.miss_cost
                * (1 - state.coverage)
                * chance,
            )
        )
    return Priority(value=sum(term.value for term in terms), terms=tuple(terms))


def at_stake(now: Sequence[needs.NeedState]) -> float:
    """The risk left: the sum of q x L x (1 - c) over the needs."""
    return sum(
        state.likelihood * state.miss_cost * (1 - state.coverage)
        for state in now
    )


def observe(
    now: Sequence[needs.NeedState],
    support: Sequence[Support],
    level_likelihood: Mapping[needs.Level, float],
) -> tuple[needs.NeedState, ...]:
    """The needs after the controller read what a lookup found.

    Support raises a need's coverage: c becomes 1 - (1 - c) x (1 - p).
    A contradiction raises nothing. Mail that contradicts what was
    known leaves the need as open as it was, however much it says.
    """
    said = {one.need: one for one in support}
    after: list[needs.NeedState] = []
    for state in now:
        one = said.get(state.kind)
        if one is None or one.contradicts:
            after.append(state)
        else:
            after.append(needs.cover(state, level_likelihood[one.level]))
    return tuple(after)


class Source(enum.StrEnum):
    """Where the need likelihoods of a run's advice come from."""

    # The controller's own plan: arm E.
    PLAN = "plan"
    # A decision model asked once before the search: arm F.
    DECISION_MODEL = "decision_model"
    # A seeded random source: arm G.
    RANDOM = "random"


class Estimate(pydantic.BaseModel, frozen=True):
    """The need likelihoods a run's advice is computed from."""

    source: Source
    likelihood: dict[needs.NeedKind, float]
    # The model that gave them, when one did.
    model: str = ""
    # The seed of a random source.
    seed: int | None = None
    # A fingerprint of what the estimator was sent, when it was sent
    # something.
    input_sha256: str = ""


class Left(pydantic.BaseModel, frozen=True):
    """What a run may still spend, as the controller is told it.

    This is the cost side. Every arm that decides after a lookup is told
    it, with or without advice, in the same words.
    """

    lookups: int
    decisions: int
    evidence_tokens: int

    def text(self) -> str:
        """The line the controller reads."""
        return (
            f"LEFT TO SPEND: {self.lookups} lookups, {self.decisions} "
            f"decisions after this one, room for about "
            f"{self.evidence_tokens} tokens of mail."
        )


class Advised(pydantic.BaseModel, frozen=True):
    """One open planned lookup with its advisory number."""

    number: int
    priority: Priority


class Advice(pydantic.BaseModel, frozen=True):
    """The advice shown at one decision: the risk side, and no more.

    What is still open, and what each open lookup might resolve. What
    is left to spend is told apart from it (`Left`). Nothing adds the
    two into one number.
    """

    states: tuple[needs.NeedState, ...]
    at_stake: float
    lookups: tuple[Advised, ...]
    # The block as the controller read it.
    text: str


ADVICE_HEADING = (
    "ADVICE. These numbers are estimates and can be wrong. They do not "
    "count the mail this lookup found. They do not decide anything: you do."
)


def advice(
    now: Sequence[needs.NeedState],
    open_lookups: Sequence[tuple[int, Lookup]],
    level_likelihood: Mapping[needs.Level, float],
) -> Advice:
    """Builds the advice for one decision, with the text that shows it.

    The text is made from the numbers alone. It does not say where the
    likelihoods come from, so arms E, F and G present it the same way.

    Args:
        now: The five needs as they stand, before the mail of the
            lookup that just ran is counted: the controller reads that
            mail in the same call.
        open_lookups: The planned lookups not yet run, with their
            numbers in the plan.
        level_likelihood: What low, medium and high mean as numbers.
    """
    advised = tuple(
        Advised(number=number, priority=priority(one, now, level_likelihood))
        for number, one in open_lookups
    )
    stake = at_stake(now)
    lines = [
        ADVICE_HEADING,
        "Risk. Per need: how likely it matters x what a miss costs x the "
        "part not yet covered.",
    ]
    lines += [
        f"  {state.kind.value}: {state.likelihood:.2f} x "
        f"{state.miss_cost:g} x {1 - state.coverage:.2f} = "
        f"{state.likelihood * state.miss_cost * (1 - state.coverage):.2f}"
        for state in now
    ]
    lines.append(f"  still at stake in all: {stake:.2f}")
    if advised:
        lines.append(
            "What each open planned lookup might take off that, by the "
            "chances given for it:"
        )
        lines += [
            f"  lookup {one.number}: {one.priority.value:.2f}"
            for one in advised
        ]
    return Advice(
        states=tuple(now),
        at_stake=stake,
        lookups=advised,
        text="\n".join(lines),
    )


def advised_number(given: Advice) -> int | None:
    """The open planned lookup the advice rates highest.

    None when no lookup is open or none has a number above zero. Of
    equal numbers the earlier lookup counts.
    """
    best: Advised | None = None
    for one in given.lookups:
        if one.priority.value > 0 and (
            best is None or one.priority.value > best.priority.value
        ):
            best = one
    return best.number if best is not None else None


def followed(decision: Decision, given: Advice) -> bool | None:
    """Whether a decision took the lookup the advice rated highest.

    None when the advice rated no lookup above zero: then there was
    nothing to follow or to override. This is recorded and nothing
    acts on it.
    """
    top = advised_number(given)
    if top is None:
        return None
    return decision.step is Step.PLANNED and decision.planned == top


_LEVELS = tuple(needs.Level)


def random_levels(seed: int, key: str) -> dict[needs.NeedKind, needs.Level]:
    """A level per need drawn from a seed: the estimate of arm G.

    The same seed and key give the same levels on every machine. The
    key is the trigger, so two triggers of one run differ.

    Args:
        seed: The seed of the whole run.
        key: What names the trigger.
    """
    drawn: dict[needs.NeedKind, needs.Level] = {}
    for kind in needs.NeedKind:
        digest = hashlib.sha256(f"{seed}:{key}:{kind.value}".encode()).digest()
        drawn[kind] = _LEVELS[digest[0] % len(_LEVELS)]
    return drawn


# --- What a run records ----------------------------------------------------


class Origin(enum.StrEnum):
    """Where a lookup that ran came from."""

    PLAN = "plan"
    NEW = "new"


class KeptBy(enum.StrEnum):
    """Who chose the mail kept from a lookup."""

    # The controller read the mail and chose.
    CONTROLLER = "controller"
    # The packer took it by rank: a fixed plan, or no decision was made.
    PACKER = "packer"


class Turn(pydantic.BaseModel, frozen=True):
    """One lookup of a run, and what was decided after it."""

    number: int
    lookup: Lookup
    origin: Origin
    # Its number in the plan. None for a lookup that is not of the plan.
    planned_number: int | None = None
    # The advisory number it had when it was chosen. None without
    # advice, and for the first lookup: no decision came before it.
    priority: Priority | None = None
    # The mail the lookup put in front of the controller, best first.
    shown_ids: tuple[str, ...] = ()
    kept_ids: tuple[str, ...] = ()
    kept_by: KeptBy = KeptBy.PACKER
    # None when no decision was made after this lookup.
    decision: Decision | None = None
    # The advice the controller read for this decision. None without.
    advice: Advice | None = None
    # The planned lookup that advice rated highest, and whether the
    # decision took it. None without advice or when it rated none.
    advised: int | None = None
    followed: bool | None = None
    # What the controller was told is left to spend. None when no
    # decision was asked for.
    left: Left | None = None
    # A fingerprint of what the controller was sent for this decision.
    input_sha256: str = ""
    # Whether the decision call of this turn was made. False: a ceiling
    # refused it, so nobody read the mail or the advice of this turn,
    # and `advice`, `left` and `input_sha256` are empty. None: the arm
    # asks for no decision, or the run was saved before this was
    # recorded (`arms.decision_sent` then reads it from the charges).
    sent: bool | None = None
    # The needs after this lookup. Empty without advice.
    states: tuple[needs.NeedState, ...] = ()
    notes: tuple[str, ...] = ()


class Exit(enum.StrEnum):
    """Why a run stopped looking things up."""

    # The plan held no lookup: nothing was searched.
    NOTHING_PLANNED = "nothing_planned"
    # Every lookup of the plan ran.
    PLAN_DONE = "plan_done"
    # The controller said stop, and could have gone on.
    STOPPED = "controller_stopped"
    # A ceiling: no lookup, no room for mail, or no time was left.
    NO_LOOKUP_LEFT = "no_lookup_left"
    NO_ROOM_LEFT = "no_evidence_room_left"
    NO_TIME_LEFT = "no_time_left"
    # No plan could be made. The run then searched once from the
    # trigger, as arm B does.
    NO_PLAN = "no_plan"
    # The run ended before it got that far.
    ENDED_EARLY = "ended_early"


# The exits a ceiling forces. The others are chosen: by the plan, or by
# the controller when it was offered more than a stop.
FORCED = frozenset({Exit.NO_LOOKUP_LEFT, Exit.NO_ROOM_LEFT, Exit.NO_TIME_LEFT})


def exit_forced(record: Record) -> bool:
    """Whether a ceiling ended the lookups of a run, not a choice.

    A run saved before a stop that was the only step offered was told
    from a chosen one says `Exit.STOPPED` for both. Its last turn
    still holds what the controller was told was left: with no lookup
    left, stop was all it could answer.
    """
    if record.exit in FORCED:
        return True
    last = record.turns[-1] if record.turns else None
    return (
        record.exit is Exit.STOPPED
        and last is not None
        and last.left is not None
        and last.left.lookups <= 0
    )


def ran_as_advised(turns: Sequence[Turn]) -> int:
    """How many advised lookups were chosen and then really ran.

    Choosing is not running: a lookup that was chosen runs only when a
    ceiling still allows it. The lookup of the next turn says whether
    it did.
    """
    return sum(
        1
        for turn, after in zip(turns, turns[1:], strict=False)
        if turn.followed is True
        and turn.advised is not None
        and after.planned_number == turn.advised
    )


class Record(pydantic.BaseModel, frozen=True):
    """What the controller of one run planned, decided and was advised."""

    # The plan as it was run. None when the model gave none.
    plan: Plan | None = None
    plan_sha256: str = ""
    # A fingerprint of what the planner was sent.
    plan_input_sha256: str = ""
    plan_notes: tuple[str, ...] = ()
    # The likelihoods the advice used. None in arms C and D.
    estimate: Estimate | None = None
    turns: tuple[Turn, ...] = ()
    exit: Exit = Exit.ENDED_EARLY
    exit_detail: str = ""
    # True when a call of the controller or of the estimator failed and
    # the run went on without it. Such a run stays in every count, and
    # is not the arm working as meant.
    degraded: bool = False
    degraded_notes: tuple[str, ...] = ()
    # Calls of the controller that a ceiling did not allow. The packer's
    # choice then stood for that lookup.
    refused: tuple[str, ...] = ()
    contradictions: tuple[str, ...] = ()
    unanswered: tuple[str, ...] = ()


_NOT_KEPT = "read by the controller at lookup {number} and not kept"


def not_kept(number: int) -> str:
    """Why found mail is not in the brief's input: the controller's choice."""
    return _NOT_KEPT.format(number=number)


def plan_problems(
    record: Record, queries: Sequence[str], *, adapts: bool
) -> list[str]:
    """Where the lookups that ran are not what the record says.

    Args:
        record: The controller's record.
        queries: The queries of the searches that ran, in order.
        adapts: False for a fixed plan (arm C): then the lookups that
            ran must be the plan's own, in the plan's order.

    Returns:
        One line per problem. Empty when there is none.
    """
    found: list[str] = []
    plan = record.plan
    if plan is None:
        return found
    if record.plan_sha256 != fingerprint(plan):
        found.append("the plan does not match its fingerprint")
    if [turn.lookup.query for turn in record.turns] != list(queries):
        found.append("the searches that ran are not the lookups recorded")
    ran = [turn.lookup for turn in record.turns]
    if not adapts and ran != plan.lookups[: len(ran)]:
        found.append("a fixed plan ran other lookups than its own, in order")
    for turn in record.turns:
        if turn.origin is Origin.PLAN:
            number = turn.planned_number
            if (
                number is None
                or not 1 <= number <= len(plan.lookups)
                or plan.lookups[number - 1] != turn.lookup
            ):
                found.append(
                    f"lookup {turn.number} is said to be of the plan and is not"
                )
        if not adapts and turn.decision is not None:
            found.append(
                f"a fixed plan made a decision at lookup {turn.number}"
            )
        if turn.kept_by is KeptBy.CONTROLLER:
            outside = [
                one for one in turn.kept_ids if one not in turn.shown_ids
            ]
            if outside:
                found.append(
                    f"lookup {turn.number} kept mail it did not show: "
                    + ", ".join(outside)
                )
    return found


def differences(first: Record, second: Record) -> list[str]:
    """Where two records of the same trigger planned or decided differently.

    Used to replay a saved run: given the saved answers of the model,
    the same lookups must run, show the same mail and keep the same.

    Returns:
        One line per difference. Empty when the two match.
    """
    found: list[str] = []
    if first.plan_sha256 != second.plan_sha256:
        found.append("the plan differs")
    if first.plan_input_sha256 != second.plan_input_sha256:
        found.append("what the planner was sent differs")
    if first.estimate != second.estimate:
        found.append("the need likelihoods of the advice differ")
    if len(first.turns) != len(second.turns):
        found.append(f"lookups: {len(first.turns)} then {len(second.turns)}")
    for one, other in zip(first.turns, second.turns, strict=False):
        number = one.number
        if (one.lookup, one.origin) != (other.lookup, other.origin):
            found.append(f"lookup {number}: another lookup ran")
        if one.shown_ids != other.shown_ids:
            found.append(f"lookup {number}: the mail offered differs")
        if one.kept_ids != other.kept_ids or one.kept_by is not other.kept_by:
            found.append(f"lookup {number}: the mail kept differs")
        one_advice = one.advice.text if one.advice is not None else ""
        other_advice = other.advice.text if other.advice is not None else ""
        if False in (one.sent, other.sent) and one.sent is not other.sent:
            # A run saved before `Turn.sent` kept the advice and the
            # input it had composed for a call that was then refused.
            # One of the two says the call was never made: what was
            # composed for it is not compared.
            found.append(
                f"lookup {number}: the decision call was refused, and "
                "only one record says so"
            )
        else:
            if one.input_sha256 != other.input_sha256:
                found.append(
                    f"lookup {number}: what the controller was sent differs"
                )
            if one_advice != other_advice:
                found.append(f"lookup {number}: the advice differs")
        if one.decision != other.decision:
            found.append(f"lookup {number}: the decision differs")
        if one.states != other.states:
            found.append(f"lookup {number}: the coverage differs")
    if (first.exit, first.exit_detail) != (second.exit, second.exit_detail):
        found.append(
            f"the exit differs: {first.exit.value} then {second.exit.value}"
        )
    if first.degraded != second.degraded:
        found.append("only one of the two is flagged degraded")
    return found


def asked_to_keep(turn: Turn) -> tuple[str, ...]:
    """The mail the controller named to keep after one lookup.

    What it asked for, which is its choice. What was then shown to the
    writer is `kept_ids`, and a difference between the two is no
    choice of the controller. Empty when it decided nothing.
    """
    if turn.kept_by is not KeptBy.CONTROLLER:
        return ()
    if turn.decision is None:
        return turn.kept_ids
    return tuple(turn.decision.keep)


def read_at(record: Record, message_id: str) -> Turn | None:
    """The lookup after which the controller read a mail and did not keep it.

    None when it never read the mail, or asked to keep it. Mail it
    asked to keep and that still did not reach the writer was lost
    after its decision: see `kept_and_lost_at`.
    """
    for turn in record.turns:
        if (
            turn.kept_by is KeptBy.CONTROLLER
            and message_id in turn.shown_ids
            and message_id not in asked_to_keep(turn)
        ):
            return turn
    return None


def kept_and_lost_at(record: Record, message_id: str) -> Turn | None:
    """The lookup after which a mail the controller kept still fell out.

    None when that did not happen to this mail.
    """
    for turn in record.turns:
        if (
            message_id in asked_to_keep(turn)
            and message_id not in turn.kept_ids
        ):
            return turn
    return None


def interleave[T](ranked: Sequence[Sequence[T]]) -> list[tuple[int, T]]:
    """Several ranked lists as one: the best of each first, in turn.

    A fixed plan packs once, from all its lookups. Taking the lists in
    turn gives every lookup its best hits before any gets its second.

    Args:
        ranked: One list per lookup, each best first.

    Returns:
        Each item with the place of its list, in the merged order.
        Repeats are not removed: the caller knows what is the same.
    """
    merged: list[tuple[int, T]] = []
    depth = max((len(one) for one in ranked), default=0)
    for rank in range(depth):
        for place, one in enumerate(ranked):
            if rank < len(one):
                merged.append((place, one[rank]))
    return merged
