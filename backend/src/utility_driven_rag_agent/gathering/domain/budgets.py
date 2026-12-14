"""Shared resource ceilings and the ledger every arm charges.

ADR-1217-2008 gives each event the same five ceilings, whichever arm runs.
The ledger is a value: charging returns a new ledger and changes nothing
else, so it is safe inside a Temporal workflow. It holds no clock. The
caller passes the elapsed time it got from its own clock port.

A charge carries the id of the step it pays for. Charging the same step
twice changes nothing, so a retried activity cannot be billed twice.
"""

import enum
from typing import Self

import pydantic

# The estimate every arm uses to size text before a model has counted it.
# A run records the model's own count next to it.
#
# Three, not the usual four: mail is dense in figures, addresses and
# header lines. Measured on 17 live writer inputs (gemma4-e4b,
# 2026-12-17): the model counted 1.07 to 1.42 times the estimate at four
# characters a token (median 1.29), so "2,000 evidence tokens" was about
# 2,600. At three it counts 0.80 to 1.07 times the estimate.
CHARS_PER_TOKEN = 3


# The most attempts one typed model call may get: the first, and two more
# when the answer does not fit its form. Each attempt is a request, so a
# run gives a call only as many as its ceilings still hold
# (`Ledger.attempts`).
MODEL_ATTEMPTS = 3


def estimate_tokens(text: str) -> int:
    """Estimates how many tokens a text is, rounding up."""
    return (len(text) + CHARS_PER_TOKEN - 1) // CHARS_PER_TOKEN


class Resource(enum.StrEnum):
    """What a run can run out of."""

    RETRIEVAL_REQUESTS = "retrieval_requests"
    EVIDENCE_TOKENS = "evidence_tokens"
    MODEL_REQUESTS = "model_requests"
    TOTAL_TOKENS = "total_tokens"
    ELAPSED_SECONDS = "elapsed_seconds"
    CONTEXT = "context"
    MONEY = "money"


class Operation(enum.StrEnum):
    """What a run asks leave to do next."""

    RETRIEVAL = "retrieval"
    # Any decision or generative model call except the writer's.
    MODEL = "model"
    WRITER = "writer"


class ChargeKind(enum.StrEnum):
    """What a charge pays for."""

    RETRIEVAL = "retrieval"
    # The deterministic memory read: no lookup, but its text is evidence.
    MEMORY = "memory"
    # Mail text packed for the writer.
    EVIDENCE = "evidence"
    # A decision or generative model call, the writer and D3 included.
    MODEL = "model"
    # Query embedding work. Traced, and outside the model request ceiling.
    EMBEDDING = "embedding"


class Ceilings(pydantic.BaseModel, frozen=True):
    """The most one event may use, and what is held back for the writer.

    The first five are the ceilings of ADR-1217-2008. The writer's share
    is taken out of them: other work may not use it, so a run that hits a
    ceiling can still write its brief.
    """

    retrieval_requests: int = pydantic.Field(default=4, ge=0)
    evidence_tokens: int = pydantic.Field(default=2000, ge=0)
    model_requests: int = pydantic.Field(default=6, ge=1)
    total_tokens: int = pydantic.Field(default=30000, ge=1)
    elapsed_seconds: float = pydantic.Field(default=120.0, gt=0)

    writer_requests: int = pydantic.Field(default=1, ge=1)
    writer_tokens: int = pydantic.Field(default=6000, ge=0)
    writer_seconds: float = pydantic.Field(default=30.0, ge=0)

    # In the currency of `Rates`. None: no cap.
    monetary_cap: float | None = pydantic.Field(default=None, ge=0)

    @pydantic.model_validator(mode="after")
    def _writer_share_fits(self) -> Self:
        if self.writer_requests > self.model_requests:
            raise ValueError("the writer's requests exceed the ceiling")
        if self.writer_tokens > self.total_tokens:
            raise ValueError("the writer's tokens exceed the ceiling")
        if self.writer_seconds >= self.elapsed_seconds:
            raise ValueError("the writer's seconds exceed the ceiling")
        return self


class Rate(pydantic.BaseModel, frozen=True):
    """What one model costs. All zero for a local model."""

    input_per_million: float = pydantic.Field(default=0.0, ge=0)
    output_per_million: float = pydantic.Field(default=0.0, ge=0)
    per_request: float = pydantic.Field(default=0.0, ge=0)


class Rates(pydantic.BaseModel, frozen=True):
    """Rates by model or tool name, with one for names not listed."""

    by_name: dict[str, Rate] = pydantic.Field(default_factory=dict[str, Rate])
    default: Rate = Rate()

    def cost(
        self, name: str, *, input_tokens: int, output_tokens: int, requests: int
    ) -> float:
        """The estimated charge for some work by one model or tool."""
        rate = self.by_name.get(name, self.default)
        return (
            rate.input_per_million * input_tokens / 1_000_000
            + rate.output_per_million * output_tokens / 1_000_000
            + rate.per_request * requests
        )


class ContextLimits(pydantic.BaseModel, frozen=True):
    """How many tokens each model reads at most, input plus output."""

    by_name: dict[str, int] = pydantic.Field(default_factory=dict[str, int])
    default: int = pydantic.Field(default=8192, ge=1)

    def limit(self, name: str) -> int:
        """The context size of one model."""
        return self.by_name.get(name, self.default)


class Charge(pydantic.BaseModel, frozen=True):
    """What one step used. Attempted work is charged even when it failed."""

    step_id: str = pydantic.Field(min_length=1)
    kind: ChargeKind
    # The model or tool that did the work.
    name: str = ""
    # Attempts, retries included.
    requests: int = pydantic.Field(default=0, ge=0)
    input_tokens: int = pydantic.Field(default=0, ge=0)
    output_tokens: int = pydantic.Field(default=0, ge=0)
    evidence_tokens: int = pydantic.Field(default=0, ge=0)
    # The time of this step alone. No second is in two charges: the
    # charge of a search holds the database's time, and the embedding of
    # its query has a charge of its own.
    seconds: float = pydantic.Field(default=0.0, ge=0)
    # True for the writer's call, which uses the share held back for it.
    writer: bool = False
    # True when the step failed or fell back, and the run went on.
    degraded: bool = False
    note: str = ""


class Refusal(pydantic.BaseModel, frozen=True):
    """Why the next operation may not start."""

    resource: Resource
    detail: str


class Usage(pydantic.BaseModel, frozen=True):
    """The totals of a ledger, as a trace and a report keep them."""

    retrieval_requests: int
    evidence_tokens: int
    memory_tokens: int
    model_requests: int
    input_tokens: int
    output_tokens: int
    total_tokens: int
    embedding_requests: int
    embedding_tokens: int
    model_seconds: float
    # All the time spent searching: embedding the queries plus the
    # database. The two parts follow, and add up to it.
    retrieval_seconds: float
    embedding_seconds: float = 0.0
    database_seconds: float = 0.0
    cost: float
    degraded_steps: int


class Ledger(pydantic.BaseModel, frozen=True):
    """Every charge of one run, and the rules for the next operation."""

    ceilings: Ceilings = Ceilings()
    rates: Rates = Rates()
    contexts: ContextLimits = ContextLimits()
    charges: tuple[Charge, ...] = ()

    def _sum(self, kind: ChargeKind, field: str) -> int:
        return sum(
            int(getattr(charge, field))
            for charge in self.charges
            if charge.kind is kind
        )

    @property
    def retrieval_requests(self) -> int:
        """Lookups so far. One hybrid query is one lookup."""
        return self._sum(ChargeKind.RETRIEVAL, "requests")

    @property
    def evidence_tokens(self) -> int:
        """Evidence tokens so far, compiled memory included."""
        return sum(charge.evidence_tokens for charge in self.charges)

    @property
    def memory_tokens(self) -> int:
        """The part of the evidence tokens that is compiled memory."""
        return self._sum(ChargeKind.MEMORY, "evidence_tokens")

    @property
    def model_requests(self) -> int:
        """Decision and generative model requests so far, retries too."""
        return self._sum(ChargeKind.MODEL, "requests")

    @property
    def total_tokens(self) -> int:
        """Input plus output tokens of the model requests so far."""
        return self._sum(ChargeKind.MODEL, "input_tokens") + self._sum(
            ChargeKind.MODEL, "output_tokens"
        )

    @property
    def cost(self) -> float:
        """The estimated charge so far, in the currency of the rates."""
        return sum(
            self.rates.cost(
                charge.name,
                input_tokens=charge.input_tokens,
                output_tokens=charge.output_tokens,
                requests=charge.requests,
            )
            for charge in self.charges
        )

    @property
    def writer_charged(self) -> bool:
        """True once the writer's call has been charged."""
        return any(charge.writer for charge in self.charges)

    def charge(self, charge: Charge) -> Self:
        """Returns the ledger with this charge added.

        A step that is already charged is not charged again: the ledger
        comes back unchanged. That makes a retried activity harmless.
        """
        if any(known.step_id == charge.step_id for known in self.charges):
            return self
        return self.model_copy(update={"charges": (*self.charges, charge)})

    def evidence_room(self) -> int:
        """How many more evidence tokens fit."""
        return max(0, self.ceilings.evidence_tokens - self.evidence_tokens)

    def refuse_evidence(self, tokens: int) -> Refusal | None:
        """Says why this much more evidence may not be added, or None."""
        if self.evidence_tokens + tokens > self.ceilings.evidence_tokens:
            return Refusal(
                resource=Resource.EVIDENCE_TOKENS,
                detail=(
                    f"{self.evidence_tokens} used, {tokens} more asked, "
                    f"ceiling {self.ceilings.evidence_tokens}"
                ),
            )
        return None

    def refuse(
        self,
        operation: Operation,
        *,
        elapsed_seconds: float,
        name: str = "",
        input_tokens: int = 0,
        output_tokens: int = 0,
    ) -> Refusal | None:
        """Says why the next operation may not start, or None if it may.

        Everything but the writer must leave the writer's share alone
        until the writer has been charged.

        Args:
            operation: What is about to run.
            elapsed_seconds: Time since the run started.
            name: The model, for its context size and its rate.
            input_tokens: The estimated size of the model's input.
            output_tokens: The most the model may answer.
        """
        ceilings = self.ceilings
        held = operation is not Operation.WRITER and not self.writer_charged
        seconds = ceilings.elapsed_seconds - (
            ceilings.writer_seconds if held else 0.0
        )
        if elapsed_seconds >= seconds:
            return Refusal(
                resource=Resource.ELAPSED_SECONDS,
                detail=f"{elapsed_seconds:.1f} s elapsed, {seconds:.1f} s open",
            )
        if operation is Operation.RETRIEVAL:
            if self.retrieval_requests + 1 > ceilings.retrieval_requests:
                return Refusal(
                    resource=Resource.RETRIEVAL_REQUESTS,
                    detail=(
                        f"{self.retrieval_requests} used, "
                        f"ceiling {ceilings.retrieval_requests}"
                    ),
                )
            return self._refuse_money(name, 0, 0)
        requests = ceilings.model_requests - (
            ceilings.writer_requests if held else 0
        )
        if self.model_requests + 1 > requests:
            return Refusal(
                resource=Resource.MODEL_REQUESTS,
                detail=f"{self.model_requests} used, {requests} open",
            )
        tokens = ceilings.total_tokens - (ceilings.writer_tokens if held else 0)
        asked = input_tokens + output_tokens
        if self.total_tokens + asked > tokens:
            return Refusal(
                resource=Resource.TOTAL_TOKENS,
                detail=(
                    f"{self.total_tokens} used, {asked} more asked, "
                    f"{tokens} open"
                ),
            )
        context = self.contexts.limit(name)
        if asked > context:
            return Refusal(
                resource=Resource.CONTEXT,
                detail=(
                    f"{asked} tokens asked, "
                    f"{name or 'the model'} reads {context}"
                ),
            )
        return self._refuse_money(name, input_tokens, output_tokens)

    def attempts(
        self,
        operation: Operation,
        *,
        input_tokens: int = 0,
        output_tokens: int = 0,
        most: int = MODEL_ATTEMPTS,
    ) -> int:
        """How many attempts of one model call the ceilings still hold.

        `refuse` says whether a call may start. This says how often it
        may be tried: a retry is a request like the first, and reads
        the input again. A call that is not the writer's leaves the
        writer's share alone in every attempt, so a retried decision
        cannot use the request held back for the brief.

        Args:
            operation: The call: the writer's, or any other model call.
            input_tokens: The estimated size of the model's input.
            output_tokens: The most the model may answer.
            most: The most attempts the call would get with room for all.

        Returns:
            The attempts that fit, 0 to `most`. 0 for a retrieval.
        """
        if operation is Operation.RETRIEVAL:
            return 0
        ceilings = self.ceilings
        held = operation is not Operation.WRITER and not self.writer_charged
        requests = (
            ceilings.model_requests
            - (ceilings.writer_requests if held else 0)
            - self.model_requests
        )
        tokens = (
            ceilings.total_tokens
            - (ceilings.writer_tokens if held else 0)
            - self.total_tokens
        )
        asked = input_tokens + output_tokens
        by_tokens = tokens // asked if asked > 0 else most
        return max(0, min(most, requests, by_tokens))

    def _refuse_money(
        self, name: str, input_tokens: int, output_tokens: int
    ) -> Refusal | None:
        cap = self.ceilings.monetary_cap
        if cap is None:
            return None
        asked = self.rates.cost(
            name,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            requests=1,
        )
        if self.cost + asked > cap:
            return Refusal(
                resource=Resource.MONEY,
                detail=f"{self.cost:.6f} spent, {asked:.6f} asked, cap {cap}",
            )
        return None

    def usage(self) -> Usage:
        """The totals so far."""
        model = [c for c in self.charges if c.kind is ChargeKind.MODEL]
        embedding = sum(
            charge.seconds
            for charge in self.charges
            if charge.kind is ChargeKind.EMBEDDING
        )
        database = sum(
            charge.seconds
            for charge in self.charges
            if charge.kind is ChargeKind.RETRIEVAL
        )
        return Usage(
            retrieval_requests=self.retrieval_requests,
            evidence_tokens=self.evidence_tokens,
            memory_tokens=self.memory_tokens,
            model_requests=self.model_requests,
            input_tokens=sum(charge.input_tokens for charge in model),
            output_tokens=sum(charge.output_tokens for charge in model),
            total_tokens=self.total_tokens,
            embedding_requests=self._sum(ChargeKind.EMBEDDING, "requests"),
            embedding_tokens=self._sum(ChargeKind.EMBEDDING, "input_tokens"),
            model_seconds=round(sum(charge.seconds for charge in model), 3),
            retrieval_seconds=round(embedding + database, 3),
            embedding_seconds=round(embedding, 3),
            database_seconds=round(database, 3),
            cost=self.cost,
            degraded_steps=sum(1 for c in self.charges if c.degraded),
        )
