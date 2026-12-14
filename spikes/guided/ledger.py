"""The arithmetic of the guided loop. Pure code: no model, no file, no clock.

The model decides what to search, open, keep and when to stop. This module
only puts numbers on things for it:

- an **estimate**: what a message is worth, worked out before anyone read
  it, with the app's frozen formula (`gathering/domain/scoring.py`);
- the **running totals**: per need, how much it matters and how much of it
  the kept messages cover;
- one line of **advice**: whether more looking is likely to pay.

It also remembers, for every message the model was offered, the estimate
it was shown and what the model then did with it. The gap between the two
is the "disappointment" of `docs/plans/utility-search-probe.md`.
"""

import hashlib
from typing import Literal

import pydantic

from utility_driven_rag_agent.gathering.domain import candidates
from utility_driven_rag_agent.gathering.domain import needs
from utility_driven_rag_agent.gathering.domain import scoring

Strength = Literal["low", "medium", "high"]

# How a message reached the model.
KEYWORD = "keyword"
ESTIMATE = "estimate"
THREAD = "thread"
# Listed in the opening message by a search that starts from the trigger.
TRIGGER = "trigger"


class Numbers(pydantic.BaseModel, frozen=True):
    """The guided loop's own numbers. Guesses, frozen before the first run.

    Everything else comes from the app's `ScoringConfig`, unchanged.
    """

    # What the model's judgment of a kept message is worth as coverage.
    # The same three values the first reading uses for low, medium, high.
    judged: dict[str, float] = {"low": 0.2, "medium": 0.5, "high": 0.8}
    # How deep in the keyword results a search looks for messages to add.
    pool: int = 50
    # How many messages a search may add because their estimate is high.
    picks: int = 3

    def digest(self) -> str:
        """A short fingerprint of these numbers, for traces and results."""
        text = self.model_dump_json()
        return hashlib.sha256(text.encode()).hexdigest()[:12]


class Offer(pydantic.BaseModel):
    """One message the model was offered, and what it did with it."""

    id: str
    # keyword: a plain search result. estimate: added by its estimate.
    # thread: shown when the model read a thread.
    via: str
    # The estimate as first shown, and the need it was highest for.
    estimate: float
    estimate_need: needs.NeedKind | None
    # The model was shown the message's text, not only a snippet.
    opened: bool = False
    # Set when the model kept it: its own judgment after reading.
    kept_need: needs.NeedKind | None = None
    kept_strength: str | None = None


class Advice(pydantic.BaseModel, frozen=True):
    """One line for the model. `stop` says which way it leans."""

    stop: bool
    text: str


def level(likelihood: float) -> str:
    """A likelihood as the word the model reads."""
    if likelihood <= 0:
        return "not needed"
    if likelihood <= 0.2:
        return "low"
    if likelihood <= 0.5:
        return "medium"
    return "high"


def shown(row: scoring.ScoreRow) -> str:
    """An estimate as one short text, such as "+1.2 for state"."""
    if row.need is None:
        return f"{row.score:+.1f}"
    return f"{row.score:+.1f} for {row.need.value}"


class Ledger:
    """The numbers of one run. Changed only by `offer`, `open` and `keep`."""

    def __init__(
        self,
        states: list[needs.NeedState],
        config: scoring.ScoringConfig,
        numbers: Numbers,
    ) -> None:
        """Starts a run's ledger.

        Args:
            states: The needs as the first reading of the trigger gave them.
            config: The app's frozen scoring numbers.
            numbers: The guided loop's own numbers.
        """
        self.states = list(states)
        self._config = config
        self._numbers = numbers
        self._hits: dict[str, candidates.Hit] = {}
        self._offers: dict[str, Offer] = {}
        # Per message found by its tie to the trigger and not by a query:
        # how strong that tie is, 0 to 1, for every need.
        self._links: dict[str, float] = {}
        self._kept: list[str] = []
        self._nothing_needed = all(s.likelihood <= 0 for s in states)

    @property
    def kept(self) -> list[str]:
        """The ids of the kept messages, in the order they were kept."""
        return list(self._kept)

    def knows(self, message_id: str) -> bool:
        """Whether this message was ever offered to the model."""
        return message_id in self._offers

    def estimate(
        self, hit: candidates.Hit, *, duplicate: bool = False
    ) -> scoring.ScoreRow:
        """What a message is worth now, before it is read.

        The app's formula on the cheap facts of the raw message. A copy of
        a kept message, or one from a kept message's thread, is worth less.
        """
        overlap = 0.0
        if duplicate:
            overlap = self._config.overlap_duplicate
        elif hit.thread_id in self._kept_threads():
            overlap = self._config.overlap_same_thread
        link = self._links.get(hit.id, 0.0)
        return scoring.score(
            scoring.Candidate(
                hit=hit,
                floor={kind: link for kind in needs.NeedKind} if link else {},
                routes=[],
            ),
            self.states,
            overlap,
            self._config,
        )

    def offer(
        self,
        hit: candidates.Hit,
        via: str,
        *,
        duplicate: bool = False,
        link: float = 0.0,
    ) -> scoring.ScoreRow:
        """Records that the model is shown this message. Returns its estimate.

        Only the first estimate of a message is remembered: that is the
        promise its later judgment is compared with.

        Args:
            hit: The message and its cheap facts.
            via: How it reached the model.
            duplicate: It copies a kept message.
            link: For a message found by its tie to the trigger, not by a
                query: how strong the tie is, 0 to 1. The app's formula
                takes it where it would take the match with a query.
        """
        if link > 0:
            self._links[hit.id] = max(link, self._links.get(hit.id, 0.0))
        row = self.estimate(hit, duplicate=duplicate)
        self._hits[hit.id] = hit
        if hit.id not in self._offers:
            self._offers[hit.id] = Offer(
                id=hit.id, via=via, estimate=row.score, estimate_need=row.need
            )
        return row

    def open(self, message_id: str) -> None:
        """Records that the model was shown this message's text."""
        self._offers[message_id].opened = True

    def opened(self, message_id: str) -> bool:
        """Whether the model was shown this message's text."""
        return self._offers[message_id].opened

    def text_of(self, message_id: str) -> dict[str, str]:
        """An offered message as a tool shows it: its facts and its text."""
        hit = self._hits[message_id]
        return {
            "id": hit.id,
            "thread_id": hit.thread_id,
            "date": hit.sent_at[:10],
            "from": hit.sender,
            "subject": hit.subject,
            "text": hit.view,
        }

    def keep(
        self, message_id: str, need: needs.NeedKind, strength: Strength
    ) -> bool:
        """Records the model's judgment of a message it read.

        The need then counts as mattering at least as much as the evidence
        is strong, so a wrong first reading can be corrected. Its coverage
        rises as in `docs/problem/04`: c becomes 1 - (1 - c) * (1 - p).

        Returns:
            False when the message was already kept. Nothing changes then.

        Raises:
            KeyError: The message was never offered in this run.
        """
        offer = self._offers[message_id]
        if message_id in self._kept:
            return False
        evidence = self._numbers.judged[strength]
        self.states = [
            needs.cover(
                state.model_copy(
                    update={"likelihood": max(state.likelihood, evidence)}
                ),
                evidence,
            )
            if state.kind is need
            else state
            for state in self.states
        ]
        offer.kept_need = need
        offer.kept_strength = strength
        self._kept.append(message_id)
        return True

    def lines(self) -> list[str]:
        """The running totals, one short line per need that matters."""
        lines = [
            f"{state.kind.value}: matters {level(state.likelihood)}, "
            f"{round(100 * state.coverage)}% covered"
            for state in self.states
            if state.likelihood > 0
        ]
        idle = [s.kind.value for s in self.states if s.likelihood <= 0]
        if idle:
            lines.append(f"{', '.join(idle)}: not needed so far")
        return lines

    def advice(self) -> Advice:
        """Whether more looking is likely to pay. Advice, not a decision."""
        config = self._config
        if len(self._kept) >= config.max_items:
            return Advice(
                stop=True,
                text=(
                    f"The budget of {config.max_items} kept messages is "
                    "spent. Write the brief."
                ),
            )
        if scoring.ceiling(self.states, config) <= 0:
            if self._nothing_needed and not self._kept:
                text = (
                    "Nothing from earlier mail seems needed for this "
                    "trigger. Writing the brief now is reasonable."
                )
            else:
                text = (
                    "What is still uncovered is not worth another lookup. "
                    "Writing the brief now is reasonable."
                )
            return Advice(stop=True, text=text)
        most = max(
            self.states,
            key=lambda s: s.likelihood * s.miss_cost * (1 - s.coverage),
        )
        still = (
            f"{most.kind.value} still matters ({level(most.likelihood)}) "
            f"and is {round(100 * most.coverage)}% covered."
        )
        best = self.best_unread()
        if best is not None and best.score > 0:
            return Advice(
                stop=False,
                text=(
                    f"{still} Best message not yet read: {best.id}, "
                    f"estimate {shown(best)}."
                ),
            )
        return Advice(
            stop=False,
            text=(
                f"{still} No message seen so far is estimated worth "
                "reading. Try other keywords, or stop if you have what "
                "is needed."
            ),
        )

    def best_unread(self) -> scoring.ScoreRow | None:
        """The best current estimate among offered, unopened messages."""
        rows = [
            self.estimate(self._hits[offer.id])
            for offer in self._offers.values()
            if not offer.opened and offer.id not in self._kept
        ]
        ordered = scoring.best_first(rows)
        return ordered[0] if ordered else None

    def report(self) -> list[Offer]:
        """Every message offered, with its estimate and what became of it."""
        return list(self._offers.values())

    def _kept_threads(self) -> set[str]:
        return {self._hits[message_id].thread_id for message_id in self._kept}
