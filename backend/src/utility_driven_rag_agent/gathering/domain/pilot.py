"""Scoring the extraction pilot: compiled claims against expected facts.

Roadmap step 2 asks four things of the extractor before the whole mailbox
is compiled. Code answers three of them here:

- Critical facts recovered. A critical expected fact is recovered when
  a claim of the same mail quotes at least half of the fact's anchor
  text and mentions the fact's key words.
- Source references valid. A claim is valid when its span is the text it
  quotes, its id and time are right, and its links point at earlier
  claims.
- Historical leakage. A claim that cites mail newer than itself, or a
  memory slice that holds a claim not older than its cutoff.

Whether a claim's sentence is supported by its quote needs a reader. The
score takes those verdicts as input and counts them.
"""

from collections.abc import Mapping, Sequence
import re

import pydantic

from utility_driven_rag_agent.gathering.domain import mail
from utility_driven_rag_agent.gathering.domain import memory
from utility_driven_rag_agent.gathering.domain import spans

CRITICAL_RECALL_REQUIRED = 0.80
SUPPORTED_REQUIRED = 0.90
REFERENCES_REQUIRED = 1.00
LEAKS_ALLOWED = 0

# The share of an expected fact's anchor a claim's quote must cover.
ANCHOR_SHARE = 0.5
_FIELDS = ("subject", "body", "quoted")


class ExpectedFact(pydantic.BaseModel, frozen=True, extra="forbid"):
    """One fact an extractor should recover from one mail."""

    id: str
    kind: memory.ClaimKind
    critical: bool
    fact: str
    field: str
    anchor: str
    must_mention: list[list[str]]


class PilotMessage(pydantic.BaseModel, frozen=True, extra="forbid"):
    """One mail of the pilot and the facts expected from it."""

    id: str
    category: str
    facts: list[ExpectedFact]


class Reference(pydantic.BaseModel, frozen=True, extra="forbid"):
    """The reference set, as `evals/pilot/reference.json` holds it."""

    version: str
    written_at: str
    written_by: str
    owner_review: str
    about: str
    selection: str
    messages: list[PilotMessage]
    # What changed between versions of the set, and why.
    revisions: list[dict[str, str]] = pydantic.Field(
        default_factory=list[dict[str, str]]
    )


class FactResult(pydantic.BaseModel, frozen=True):
    """Whether one expected fact was recovered, and by which claim."""

    fact_id: str
    message_id: str
    critical: bool
    recovered: bool
    claim_id: str | None
    kind_agrees: bool
    # Claims that quote and name the fact and were judged unsupported.
    # They recover nothing.
    unsupported_matches: list[str] = pydantic.Field(default_factory=list[str])


class ClaimResult(pydantic.BaseModel, frozen=True):
    """What is wrong with one claim's references. Empty means valid."""

    claim_id: str
    message_id: str
    problems: list[str]


class Score(pydantic.BaseModel, frozen=True):
    """The pilot's numerators and denominators, and every failure."""

    reference_version: str
    compiler_version: str
    messages: int
    failed_messages: list[str]
    claims: int
    critical_recovered: int
    critical_total: int
    facts_recovered: int
    facts_total: int
    kinds_agree: int
    references_valid: int
    leaks: list[str]
    # None until a reader has judged the claims.
    supported: int | None
    judged: int | None
    facts: list[FactResult]
    invalid_claims: list[ClaimResult]
    unsupported_claims: list[str]

    @property
    def critical_recall(self) -> float:
        """The share of critical facts recovered."""
        return _share(self.critical_recovered, self.critical_total)

    @property
    def references_share(self) -> float:
        """The share of claims whose references are valid."""
        return _share(self.references_valid, self.claims)

    @property
    def supported_share(self) -> float | None:
        """The share of judged claims that are supported, once judged."""
        if self.supported is None or self.judged is None:
            return None
        return _share(self.supported, self.judged)

    def passed(self) -> bool:
        """True when all four pilot checks hold. Unjudged is not passed."""
        supported = self.supported_share
        return (
            not self.failed_messages
            and self.critical_recall >= CRITICAL_RECALL_REQUIRED
            and supported is not None
            and self.judged == self.claims
            and supported >= SUPPORTED_REQUIRED
            and self.references_share >= REFERENCES_REQUIRED
            and len(self.leaks) <= LEAKS_ALLOWED
        )


def _share(part: int, whole: int) -> float:
    return part / whole if whole else 1.0


def mentions(text: str, groups: Sequence[Sequence[str]]) -> bool:
    """True when the text has a word from every group.

    A word matches at the start of a word, in any case, so "refus"
    matches "refused". Figures match with or without their commas.
    """
    lowered = text.lower()
    plain = lowered.replace(",", "")

    def has(word: str) -> bool:
        wanted = word.lower()
        return bool(
            re.search(rf"(?<![a-z0-9]){re.escape(wanted)}", lowered)
            or re.search(
                rf"(?<![a-z0-9]){re.escape(wanted.replace(',', ''))}", plain
            )
        )

    return all(any(has(word) for word in group) for group in groups)


def _recovers(
    claim: memory.Claim, fact: ExpectedFact, message: mail.Message
) -> bool:
    text: str = getattr(message, fact.field)
    anchor = spans.find(text, fact.anchor)
    if anchor is None:
        return False
    needed = ANCHOR_SHARE * (anchor[1] - anchor[0])
    quoted = any(
        span.message_id == message.id
        and span.field == fact.field
        and spans.overlap((span.start, span.end), anchor) >= needed
        for span in claim.sources
    )
    return quoted and mentions(claim.text, fact.must_mention)


def reference_problems(
    reference: Reference, messages: Mapping[str, mail.Message]
) -> list[str]:
    """What is wrong with the reference set itself. Empty means usable."""
    problems: list[str] = []
    seen: set[str] = set()
    for expected in reference.messages:
        message = messages.get(expected.id)
        if message is None:
            problems.append(f"{expected.id}: not in the mailbox")
            continue
        for fact in expected.facts:
            if fact.id in seen:
                problems.append(f"{fact.id}: used twice")
            seen.add(fact.id)
            if fact.field not in _FIELDS:
                problems.append(f"{fact.id}: no field {fact.field!r}")
            elif spans.find(getattr(message, fact.field), fact.anchor) is None:
                problems.append(f"{fact.id}: anchor is not in the mail")
            if not mentions(fact.fact, fact.must_mention):
                problems.append(f"{fact.id}: its own text lacks its key words")
    return problems


# The one problem a hand-written claim may have: its id is a name.
ID_MISMATCH = "claim_id does not match its content"


def claim_problems(
    claim: memory.Claim,
    messages: Mapping[str, mail.Message],
    claims: Mapping[str, memory.Claim],
) -> list[str]:
    """What is wrong with one claim's id, sources, time and links."""
    problems: list[str] = []
    if not claim.sources:
        problems.append("no source")
    newest = ""
    for span in claim.sources:
        message = messages.get(span.message_id)
        if message is None:
            problems.append(f"source {span.message_id} is not in the mailbox")
            continue
        newest = max(newest, message.sent_at)
        if span.field not in _FIELDS:
            problems.append(f"no field {span.field!r}")
            continue
        text: str = getattr(message, span.field)
        if span.end <= span.start or text[span.start : span.end] != span.quote:
            problems.append(f"span in {span.message_id} is not its quote")
            continue
        # The right words at the wrong place are a wrong source too.
        misplaced = spans.misplaced(
            text,
            span.start,
            span.end,
            claim.text,
            (
                *claim.keys.people,
                *claim.keys.organizations,
                *claim.keys.projects,
            ),
        )
        if misplaced is not None:
            problems.append(f"span in {span.message_id} {misplaced}")
    if newest and claim.observed_at != newest:
        problems.append("observed_at is not the source's sent time")
    expected_id = memory.claim_id(
        mailbox=claim.mailbox,
        kind=claim.kind,
        text=claim.text,
        source_ids=[span.message_id for span in claim.sources],
        compiler_version=claim.compiler_version,
    )
    if claim.claim_id != expected_id:
        problems.append(ID_MISMATCH)
    if (
        claim.valid_from
        and claim.valid_to
        and claim.valid_to < claim.valid_from
    ):
        problems.append("validity ends before it starts")
    for linked in (*claim.supersedes, *claim.cancels):
        earlier = claims.get(linked)
        if earlier is None:
            problems.append(f"link to unknown claim {linked}")
        elif earlier.observed_at >= claim.observed_at:
            problems.append(f"link to {linked}, which is not earlier")
        elif earlier.mailbox != claim.mailbox:
            problems.append(f"link to {linked} in another mailbox")
    return problems


def leaks(
    claims: Sequence[memory.Claim],
    aliases: Sequence[memory.Alias],
    messages: Mapping[str, mail.Message],
    triggers: Sequence[mail.Message],
    *,
    access_scopes: Sequence[str],
) -> list[str]:
    """Every way later mail reached an earlier view. Empty means none.

    Two checks. A claim must not cite mail sent after the time it says it
    was observed. And for each trigger, the slice taken at the trigger's
    own time must hold only claims observed strictly before it.
    """
    found: list[str] = []
    for claim in claims:
        for span in claim.sources:
            message = messages.get(span.message_id)
            if message is not None and message.sent_at > claim.observed_at:
                found.append(
                    f"{claim.claim_id} cites {message.id}, sent after it"
                )
    for trigger in triggers:
        mailboxes = sorted({claim.mailbox for claim in claims})
        versions = sorted({claim.compiler_version for claim in claims})
        for mailbox in mailboxes:
            for version in versions:
                known = memory.vocabulary(claims, aliases, trigger.sent_at)
                taken = memory.select_slice(
                    memory.SliceRequest(
                        mailbox=mailbox,
                        access_scopes=tuple(access_scopes),
                        cutoff=trigger.sent_at,
                        keys=memory.trigger_keys(trigger, known),
                        allowance_tokens=1_000_000,
                        compiler_version=version,
                    ),
                    claims,
                    aliases,
                )
                found += [
                    f"slice at {trigger.id} holds {entry.claim.claim_id}"
                    for entry in taken.entries
                    if entry.claim.observed_at >= trigger.sent_at
                    or any(
                        span.message_id == trigger.id
                        for span in entry.claim.sources
                    )
                ]
    return found


def score(
    reference: Reference,
    claims_by_message: Mapping[str, Sequence[memory.Claim]],
    aliases: Sequence[memory.Alias],
    messages: Mapping[str, mail.Message],
    *,
    compiler_version: str,
    access_scopes: Sequence[str],
    failed_messages: Sequence[str] = (),
    supported: Mapping[str, bool] | None = None,
) -> Score:
    """Scores one pilot attempt.

    Args:
        reference: The expected facts.
        claims_by_message: The compiled claims of each pilot mail.
        aliases: The compiled aliases.
        messages: Every mail a claim may cite, by id.
        compiler_version: The version that compiled the claims.
        access_scopes: The scopes the leakage replay may read.
        failed_messages: Pilot mails whose compilation failed.
        supported: A reader's verdict per claim id, once there is one.
            With it, a fact is recovered only by a claim judged
            supported. Without it the count is provisional, and
            `Score.passed` is false.
    """
    every = [claim for found in claims_by_message.values() for claim in found]
    by_id = {claim.claim_id: claim for claim in every}
    facts: list[FactResult] = []
    for expected in reference.messages:
        message = messages[expected.id]
        own = claims_by_message.get(expected.id, ())
        for fact in expected.facts:
            matching = [
                claim for claim in own if _recovers(claim, fact, message)
            ]
            # Once a reader has judged the claims, only a claim judged
            # supported recovers a fact. A claim that quotes the right
            # place and names the right words can still say the opposite.
            # A claim without a verdict counts as not supported.
            sound = (
                matching
                if supported is None
                else [
                    claim
                    for claim in matching
                    if supported.get(claim.claim_id, False)
                ]
            )
            hit = sound[0] if sound else None
            facts.append(
                FactResult(
                    fact_id=fact.id,
                    message_id=expected.id,
                    critical=fact.critical,
                    recovered=hit is not None,
                    claim_id=hit.claim_id if hit else None,
                    kind_agrees=hit is not None and hit.kind is fact.kind,
                    unsupported_matches=[
                        claim.claim_id
                        for claim in matching
                        if claim not in sound
                    ],
                )
            )
    invalid = [
        ClaimResult(
            claim_id=claim.claim_id,
            message_id=claim.sources[0].message_id if claim.sources else "",
            problems=problems,
        )
        for claim in every
        if (problems := claim_problems(claim, messages, by_id))
    ]
    critical = [fact for fact in facts if fact.critical]
    judged = (
        None
        if supported is None
        else [claim for claim in every if claim.claim_id in supported]
    )
    return Score(
        reference_version=reference.version,
        compiler_version=compiler_version,
        messages=len(reference.messages),
        failed_messages=list(failed_messages),
        claims=len(every),
        critical_recovered=sum(1 for fact in critical if fact.recovered),
        critical_total=len(critical),
        facts_recovered=sum(1 for fact in facts if fact.recovered),
        facts_total=len(facts),
        kinds_agree=sum(1 for fact in facts if fact.kind_agrees),
        references_valid=len(every) - len(invalid),
        leaks=leaks(
            every,
            aliases,
            messages,
            [messages[expected.id] for expected in reference.messages],
            access_scopes=access_scopes,
        ),
        supported=(
            None
            if judged is None or supported is None
            else sum(1 for claim in judged if supported[claim.claim_id])
        ),
        judged=None if judged is None else len(judged),
        facts=facts,
        invalid_claims=invalid,
        unsupported_claims=(
            []
            if judged is None or supported is None
            else [
                claim.claim_id
                for claim in judged
                if not supported[claim.claim_id]
            ]
        ),
    )
