"""Arms C to G: a model plans the lookups of a run, on the shared pipeline.

Arm B searches once, with the trigger's own text. In these arms a model,
the controller, first reads the trigger and the memory slice and says
what is still missing and what to look up:

C  runs the lookups of that plan, all of them, in its order. The plan
   is fixed before the first search and nothing changes it.
D  reads what each lookup found and decides: which of its mail to keep,
   and whether to run a planned lookup, another one, or stop.
E  is D, shown advice at each decision (`control.advice`), computed
   from the likelihoods of its own plan.
F  is E with the likelihoods of a decision model asked once, before
   the plan.
G  is E with likelihoods drawn from a seed.

The memory read, the search, the packer and the writer are arm B's:
every step goes through `pipeline.Run`. Code checks what the controller
asks for and holds the ceilings. It decides nothing for it. When a call
of the controller fails, the run goes on the way an arm without that
call would, and says so.
"""

from collections.abc import Mapping, Sequence
import hashlib
from typing import Protocol

import pydantic

from utility_driven_rag_agent.gathering.application import gathering_service
from utility_driven_rag_agent.gathering.application import pipeline
from utility_driven_rag_agent.gathering.domain import arms
from utility_driven_rag_agent.gathering.domain import budgets
from utility_driven_rag_agent.gathering.domain import control
from utility_driven_rag_agent.gathering.domain import mail
from utility_driven_rag_agent.gathering.domain import needs
from utility_driven_rag_agent.gathering.domain import packing
from utility_driven_rag_agent.gathering.domain import traces

PLAN = "controller_plan"
DECISION = "controller_decision"
ESTIMATE = "need_estimate"
# The most the controller may answer, per call.
PLAN_OUTPUT_TOKENS = 1000
DECISION_OUTPUT_TOKENS = 700
# Below this much room no mail can be shown: the packer shows at least
# `packing.MIN_CHARS` of a mail's text. A lookup then cannot add anything.
MIN_ROOM_TOKENS = packing.MIN_TOKENS


class Planned(pydantic.BaseModel, frozen=True):
    """What the plan call gave: a plan, or why there is none."""

    plan: control.Plan | None
    step: traces.TraceStep
    # Attempts, retries included.
    requests: int = 1
    detail: str = ""


class Decided(pydantic.BaseModel, frozen=True):
    """What a decision call gave: a decision, or why there is none."""

    decision: control.Decision | None
    step: traces.TraceStep
    requests: int = 1
    detail: str = ""


class Estimated(pydantic.BaseModel, frozen=True):
    """What the decision model gave for the five needs, or why nothing."""

    likelihood: dict[needs.NeedKind, float] | None
    # None when no request was made.
    step: traces.TraceStep | None = None
    requests: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    # The time of the request alone.
    seconds: float = 0.0
    # True when the request was made earlier, in a batch. Its seconds
    # then count as time of this run on top of the clock's.
    batched: bool = False
    detail: str = ""


class Ask(pydantic.BaseModel, frozen=True):
    """What the controller is shown for one decision."""

    plan: control.Plan
    # The lookups that ran before this one, with what was decided.
    turns: tuple[control.Turn, ...]
    # The lookup that just ran.
    number: int
    lookup: control.Lookup
    planned_number: int | None
    # The mail it found that was not seen before, as far as there is
    # room for it, best first.
    candidates: tuple[packing.Shown, ...]
    # The mail kept from earlier lookups.
    kept: tuple[packing.Shown, ...]
    # The numbers of the planned lookups that have not run.
    open_numbers: tuple[int, ...]
    left: control.Left
    # The next steps that can be chosen, as `control.options` gives them.
    options: tuple[str, ...]
    # The advice block, as text. Empty in arm D.
    advice: str = ""


class Controller(Protocol):
    """The model calls of the controller.

    Composing and sending are apart, as for the writer: a ceiling can
    stop a call after its input is known, and a saved run can be
    checked against the input it was sent.
    """

    def compose_plan(
        self, request: gathering_service.RunRequest, memory: str
    ) -> tuple[str, str]:
        """Returns the system text and the prompt of the plan call.

        Args:
            request: The run's request, for the trigger and the goal.
            memory: The memory slice as text. Empty when there is none.
        """
        ...

    async def plan(
        self, system: str, prompt: str, *, seconds: float, attempts: int = 1
    ) -> Planned:
        """Asks for the plan. A failed call gives none and says why.

        Args:
            system: The system text, as composed.
            prompt: The prompt, as composed.
            seconds: The most the call may take.
            attempts: The most requests the call may make, retries
                after an answer that does not fit its form included.
        """
        ...

    def compose_decision(
        self, request: gathering_service.RunRequest, ask: Ask
    ) -> tuple[str, str]:
        """Returns the system text and the prompt of one decision call."""
        ...

    async def decide(
        self,
        system: str,
        prompt: str,
        *,
        options: Sequence[str],
        seconds: float,
        attempts: int = 1,
    ) -> Decided:
        """Asks for one decision. A failed call gives none and says why.

        Args:
            system: The system text, as composed.
            prompt: The prompt, as composed.
            options: The next steps that can be chosen. The reply must
                name one of them.
            seconds: The most the call may take.
            attempts: The most requests the call may make, retries
                after an answer that does not fit its form included.
        """
        ...


class NeedEstimator(Protocol):
    """The decision model of arm F: five likelihoods before the search."""

    @property
    def model_name(self) -> str:
        """The model, for the ledger and the trace."""
        ...

    @property
    def output_tokens(self) -> int:
        """The most the model may answer."""
        ...

    def compose(
        self, request: gathering_service.RunRequest, memory: str
    ) -> str:
        """Returns what the model is sent for this trigger."""
        ...

    async def estimate(self, prompt: str, *, seconds: float) -> Estimated:
        """Asks once. An invalid or missing answer gives no likelihoods."""
        ...


def fingerprint(*parts: str) -> str:
    """A fingerprint of what a model was sent."""
    return hashlib.sha256("\x00".join(parts).encode("utf-8")).hexdigest()


class _Next(pydantic.BaseModel, frozen=True):
    """The lookup to run next, and where it comes from."""

    lookup: control.Lookup
    origin: control.Origin
    planned_number: int | None = None
    priority: control.Priority | None = None


class _Work:
    """The controller's record of one run while it is being made."""

    def __init__(self) -> None:
        self.plan: control.Plan | None = None
        self.plan_sha256 = ""
        self.plan_input_sha256 = ""
        self.plan_notes: tuple[str, ...] = ()
        self.estimate: control.Estimate | None = None
        self.turns: list[control.Turn] = []
        self.exit = control.Exit.ENDED_EARLY
        self.exit_detail = ""
        self.degraded: list[str] = []
        self.refused: list[str] = []

    def end(self, reason: control.Exit, detail: str = "") -> None:
        """Says why the run stopped looking things up."""
        self.exit = reason
        self.exit_detail = detail

    def record(self) -> control.Record:
        """The record as it stands."""
        decisions = [
            turn.decision for turn in self.turns if turn.decision is not None
        ]
        contradictions = dict.fromkeys(
            line for one in decisions for line in one.contradictions
        )
        return control.Record(
            plan=self.plan,
            plan_sha256=self.plan_sha256,
            plan_input_sha256=self.plan_input_sha256,
            plan_notes=self.plan_notes,
            estimate=self.estimate,
            turns=tuple(self.turns),
            exit=self.exit,
            exit_detail=self.exit_detail,
            degraded=bool(self.degraded),
            degraded_notes=tuple(self.degraded),
            refused=tuple(self.refused),
            contradictions=tuple(contradictions),
            # What is open at the end is what the last decision left open.
            unanswered=tuple(decisions[-1].unanswered) if decisions else (),
        )


def _seconds(run: pipeline.Run) -> float:
    """The time a call other than the writer's may still take."""
    ceilings = run.parts.ceilings
    left = min(
        ceilings.elapsed_seconds - ceilings.writer_seconds,
        run.request.time_limit_seconds,
    )
    return max(left - run.elapsed(), 1.0)


def _may_search(run: pipeline.Run) -> tuple[control.Exit, str] | None:
    """Why no further lookup may start, or None when one may."""
    refusal = run.ledger.refuse(
        budgets.Operation.RETRIEVAL, elapsed_seconds=run.elapsed()
    )
    if refusal is None:
        return None
    if refusal.resource is budgets.Resource.ELAPSED_SECONDS:
        return control.Exit.NO_TIME_LEFT, refusal.detail
    return control.Exit.NO_LOOKUP_LEFT, refusal.detail


# The reason recorded when a plan of no lookup also keeps memory back.
NOTHING_PLANNED_NOTHING_SHOWN = (
    "the plan asks for no lookup, so the memory read is not shown either"
)


class ControllerAgent:
    """Runs arm C, D, E, F or G on the shared pipeline.

    Implements `gathering_service.GatheringAgent`.
    """

    def __init__(
        self,
        *,
        built: pipeline.Parts,
        controller: Controller,
        miss_cost: Mapping[needs.NeedKind, float],
        level_likelihood: Mapping[needs.Level, float],
        estimator: NeedEstimator | None = None,
        seed: int = 0,
        plan_output_tokens: int = PLAN_OUTPUT_TOKENS,
        decision_output_tokens: int = DECISION_OUTPUT_TOKENS,
        quiet_when_nothing_planned: bool = False,
    ) -> None:
        """Initializes the agent.

        Args:
            built: What the run is built from, as for arm B
                (`pipeline.parts`).
            controller: The model calls of the controller.
            miss_cost: What missing each need costs: the L of the advice.
            level_likelihood: What none, low, medium and high mean as
                numbers.
            estimator: The decision model. Arm F only.
            seed: The seed of arm G's likelihoods.
            plan_output_tokens: The most the plan call may answer.
            decision_output_tokens: The most a decision call may answer.
            quiet_when_nothing_planned: A change under test, off for
                arms C to G as they are compared. When the plan asks
                for no lookup, the memory that was read is not shown
                to the writer either: a plan that needs nothing is
                taken at its word.

        Raises:
            ValueError: The arm has no controller, or it is arm F
                without a decision model, or another arm with one.
        """
        arm = built.arm
        if not arms.has_controller(arm):
            raise ValueError(f"Arm {arm.value} has no controller.")
        if (arm is arms.Arm.F) != (estimator is not None):
            raise ValueError(
                "Arm F asks a decision model, and only arm F does: "
                f"arm {arm.value} was given "
                + ("none." if estimator is None else "one.")
            )
        self._parts = built
        self._controller = controller
        self._miss_cost = dict(miss_cost)
        self._levels = dict(level_likelihood)
        self._estimator = estimator
        self._seed = seed
        self._plan_tokens = plan_output_tokens
        self._decision_tokens = decision_output_tokens
        self._quiet = quiet_when_nothing_planned

    def decision_input(
        self, request: gathering_service.RunRequest
    ) -> tuple[str, str | None]:
        """What the decision model is sent for a request. Arm F only.

        For asking it ahead of the runs, case by case (ADR-1217-2007).
        The memory is read as a run reads it, so the text is the one
        the run itself composes.

        Returns:
            The input, and the digest of the memory slice inside it.
            None for a run that reads no slice.

        Raises:
            ValueError: The arm asks no decision model.
            pipeline.StoppedError: The memory could not be read.
        """
        estimator = self._estimator
        if estimator is None:
            raise ValueError("Only arm F asks a decision model.")
        run = pipeline.Run(self._parts, request)
        run.read_memory()
        read = run.read
        return (
            estimator.compose(request, read.block if read is not None else ""),
            read.slice.digest if read is not None else None,
        )

    def decision_refusal(self, prompt: str) -> str | None:
        """Why an input may not be sent to the decision model, or None.

        The check a run makes before it asks: the request count, the
        tokens and the model's context, on a ledger with nothing
        charged but the memory a run would have read.
        """
        estimator = self._estimator
        if estimator is None:
            raise ValueError("Only arm F asks a decision model.")
        built = self._parts
        refusal = budgets.Ledger(
            ceilings=built.ceilings, contexts=built.contexts
        ).refuse(
            budgets.Operation.MODEL,
            elapsed_seconds=0.0,
            name=estimator.model_name,
            input_tokens=budgets.estimate_tokens(prompt),
            output_tokens=estimator.output_tokens,
        )
        return refusal.detail if refusal is not None else None

    async def gather(
        self, request: gathering_service.RunRequest
    ) -> gathering_service.RunOutcome:
        """Runs one trigger: memory, plan, lookups, write.

        Never raises for a run that ends early: the brief then says why.
        """
        run = pipeline.Run(self._parts, request)
        work = _Work()
        run.controller = work.record
        arm = self._parts.arm
        try:
            # 0. The memory slice, as in arm B.
            run.read_memory()
            # 1. Arms F and G: where the likelihoods come from.
            if arm is arms.Arm.F:
                await self._estimate(run, work)
            elif arm is arms.Arm.G:
                self._draw(run, work)
            # 2. The plan, before any search.
            plan = await self._plan(run, work)
            if self._quiet and plan is not None and not plan.lookups:
                run.withhold_memory(NOTHING_PLANNED_NOTHING_SHOWN)
            # 3. The lookups.
            if plan is None:
                await self._as_arm_b(run, work)
            elif arms.adapts(arm):
                await self._adapt(run, work, plan)
            else:
                await self._fixed(run, work, plan)
        except pipeline.StoppedError as stopped:
            return stopped.outcome
        # 4. The brief, from the trigger, the memory and what was kept.
        return await run.write()

    def _draw(self, run: pipeline.Run, work: _Work) -> None:
        """Arm G: likelihoods from the seed and the trigger."""
        message = run.request.trigger_message
        key = message.id if message is not None else run.request.trigger
        drawn = control.random_levels(self._seed, key)
        work.estimate = control.Estimate(
            source=control.Source.RANDOM,
            likelihood={
                kind: self._levels[level] for kind, level in drawn.items()
            },
            seed=self._seed,
        )

    async def _estimate(self, run: pipeline.Run, work: _Work) -> None:
        """Arm F: one request to the decision model, before the plan.

        Without a usable answer the run goes on with no numerical
        advice, as arm D does, and is flagged.
        """
        estimator = self._estimator
        if estimator is None:
            return
        memory = run.read.block if run.read is not None else ""
        prompt = estimator.compose(run.request, memory)
        refusal = run.ledger.refuse(
            budgets.Operation.MODEL,
            elapsed_seconds=run.elapsed(),
            name=estimator.model_name,
            input_tokens=budgets.estimate_tokens(prompt),
            output_tokens=estimator.output_tokens,
        )
        if refusal is not None:
            work.degraded.append(
                f"the decision model was not asked ({refusal.detail}): "
                "no numerical advice"
            )
            return
        got = await estimator.estimate(prompt, seconds=_seconds(run))
        if got.step is not None:
            run.steps.append(
                got.step.model_copy(
                    update={
                        "arguments": {
                            **got.step.arguments,
                            "input_sha256": fingerprint(prompt),
                            "batched": got.batched,
                        }
                    }
                )
            )
        run.ledger = run.ledger.charge(
            budgets.Charge(
                step_id="estimate-1",
                kind=budgets.ChargeKind.MODEL,
                name=estimator.model_name,
                requests=got.requests,
                input_tokens=got.input_tokens,
                output_tokens=got.output_tokens,
                seconds=got.seconds,
                degraded=got.likelihood is None,
                note=got.detail,
            )
        )
        if got.batched:
            run.earlier_seconds += got.seconds
        if got.likelihood is None:
            work.degraded.append(
                f"the decision model gave no likelihoods ({got.detail}): "
                "no numerical advice"
            )
            return
        work.estimate = control.Estimate(
            source=control.Source.DECISION_MODEL,
            likelihood=got.likelihood,
            model=estimator.model_name,
            input_sha256=fingerprint(prompt),
        )

    async def _plan(
        self, run: pipeline.Run, work: _Work
    ) -> control.Plan | None:
        """The plan call. None when no plan could be made."""
        built = run.parts
        memory = run.read.block if run.read is not None else ""
        system, prompt = self._controller.compose_plan(run.request, memory)
        work.plan_input_sha256 = fingerprint(system, prompt)
        refusal = run.ledger.refuse(
            budgets.Operation.MODEL,
            elapsed_seconds=run.elapsed(),
            name=built.model_name,
            input_tokens=budgets.estimate_tokens(system + prompt),
            output_tokens=self._plan_tokens,
        )
        if refusal is not None:
            work.refused.append(f"no plan was allowed ({refusal.detail})")
            return None
        planned = await self._controller.plan(
            system,
            prompt,
            seconds=_seconds(run),
            attempts=run.ledger.attempts(
                budgets.Operation.MODEL,
                input_tokens=budgets.estimate_tokens(system + prompt),
                output_tokens=self._plan_tokens,
            ),
        )
        plan: control.Plan | None = None
        stamp: dict[str, object] = {}
        if planned.plan is not None:
            plan, work.plan_notes = control.check_plan(
                planned.plan, lookups=built.ceilings.retrieval_requests
            )
            work.plan = plan
            work.plan_sha256 = control.fingerprint(plan)
            # In the trace the fingerprint stands in the plan's own
            # step, which comes before every search step.
            stamp = {"plan_sha256": work.plan_sha256}
        run.steps.append(
            planned.step.model_copy(
                update={
                    "arguments": {
                        **planned.step.arguments,
                        "input_sha256": work.plan_input_sha256,
                    },
                    "result": {**planned.step.result, **stamp},
                }
            )
        )
        run.ledger = run.ledger.charge(
            budgets.Charge(
                step_id="plan-1",
                kind=budgets.ChargeKind.MODEL,
                name=built.model_name,
                requests=planned.requests,
                input_tokens=planned.step.input_tokens,
                output_tokens=planned.step.output_tokens,
                seconds=planned.step.latency_seconds,
                degraded=plan is None,
                note=planned.detail,
            )
        )
        if plan is None:
            work.degraded.append(
                f"the controller gave no plan ({planned.detail})"
            )
            return None
        if built.arm is arms.Arm.E:
            work.estimate = control.Estimate(
                source=control.Source.PLAN,
                likelihood={
                    kind: self._levels[level]
                    for kind, level in plan.levels().items()
                },
                model=built.model_name,
                input_sha256=work.plan_input_sha256,
            )
        return plan

    async def _as_arm_b(self, run: pipeline.Run, work: _Work) -> None:
        """Without a plan: one search with the trigger's text, as arm B."""
        stop = _may_search(run)
        if stop is not None:
            work.end(control.Exit.NO_PLAN, f"no plan, and no search: {stop[1]}")
            return
        work.end(
            control.Exit.NO_PLAN,
            "no plan: searched once with the trigger's own text, as arm B does",
        )
        found = await run.search(pipeline.query_text(run.request))
        run.take(packing.pack(found, budget=run.ledger.evidence_room()))

    async def _fixed(
        self, run: pipeline.Run, work: _Work, plan: control.Plan
    ) -> None:
        """Arm C: every lookup of the plan, then one packing of them all."""
        found: list[list[mail.Message]] = []
        work.end(
            control.Exit.PLAN_DONE
            if plan.lookups
            else control.Exit.NOTHING_PLANNED
        )
        for number, lookup in enumerate(plan.lookups, start=1):
            stop = _may_search(run)
            if stop is not None:
                work.end(*stop)
                break
            # The turn is recorded before the search, so a search that
            # fails still shows which lookup it was.
            work.turns.append(
                control.Turn(
                    number=number,
                    lookup=lookup,
                    origin=control.Origin.PLAN,
                    planned_number=number,
                )
            )
            found.append(await run.search(lookup.query))
        if not found:
            return
        # One list of them all: the best of each lookup first, in turn.
        source: dict[str, int] = {}
        merged: list[mail.Message] = []
        for place, message in control.interleave(found):
            if message.id not in source:
                source[message.id] = place
                merged.append(message)
        packed = packing.pack(merged, budget=run.ledger.evidence_room())
        run.take(packed)
        work.turns = [
            turn.model_copy(
                update={
                    "kept_ids": tuple(
                        one.message_id
                        for one in packed.mails
                        if source[one.message_id] == place
                    )
                }
            )
            for place, turn in enumerate(work.turns)
        ]

    async def _adapt(
        self, run: pipeline.Run, work: _Work, plan: control.Plan
    ) -> None:
        """Arms D to G: after each lookup the controller decides."""
        if not plan.lookups:
            work.end(control.Exit.NOTHING_PLANNED)
            return
        ceilings = run.parts.ceilings
        states: tuple[needs.NeedState, ...] = ()
        if work.estimate is not None:
            states = control.states(work.estimate.likelihood, self._miss_cost)
        open_numbers = list(range(1, len(plan.lookups) + 1))
        seen: set[str] = set()
        nxt = _Next(
            lookup=plan.lookups[0],
            origin=control.Origin.PLAN,
            planned_number=1,
        )
        while True:
            stop = _may_search(run)
            if stop is not None:
                work.end(*stop)
                return
            room = run.ledger.evidence_room()
            if room < MIN_ROOM_TOKENS:
                work.end(
                    control.Exit.NO_ROOM_LEFT,
                    f"{room} evidence tokens left: no mail could be added",
                )
                return
            if nxt.planned_number is not None:
                open_numbers.remove(nxt.planned_number)
            number = len(work.turns) + 1
            turn = control.Turn(
                number=number,
                lookup=nxt.lookup,
                origin=nxt.origin,
                planned_number=nxt.planned_number,
                priority=nxt.priority,
                states=states,
            )
            work.turns.append(turn)
            found = await run.search(nxt.lookup.query)
            by_id = {message.id: message for message in found}
            # What this lookup adds: mail no earlier lookup showed, as
            # far as the room left can hold it. The controller never
            # reads more mail than the brief could still be given.
            offer = packing.pack(
                [message for message in found if message.id not in seen],
                budget=room,
                already=run.shown,
            )
            candidates = offer.mails
            ids = tuple(one.message_id for one in candidates)
            seen.update(ids)
            turn = turn.model_copy(update={"shown_ids": ids})
            work.turns[-1] = turn
            if not candidates and any(
                one.reason == packing.NO_ROOM for one in offer.skipped
            ):
                run.take(offer)
                work.end(
                    control.Exit.NO_ROOM_LEFT,
                    f"lookup {number} found mail and none of it fits the "
                    f"{room} evidence tokens left",
                )
                return
            lookups_left = (
                ceilings.retrieval_requests - run.ledger.retrieval_requests
            )
            decisions_left = (
                ceilings.model_requests
                - ceilings.writer_requests
                - run.ledger.model_requests
                - 1
            )
            left = control.Left(
                lookups=lookups_left,
                decisions=max(decisions_left, 0),
                evidence_tokens=room,
            )
            given: control.Advice | None = None
            if states:
                given = control.advice(
                    states,
                    [(one, plan.lookups[one - 1]) for one in open_numbers],
                    self._levels,
                )
            ask = Ask(
                plan=plan,
                turns=tuple(work.turns[:-1]),
                number=number,
                lookup=nxt.lookup,
                planned_number=nxt.planned_number,
                candidates=candidates,
                kept=run.shown,
                open_numbers=tuple(open_numbers),
                left=left,
                options=control.options(
                    open_numbers, may_look_up=lookups_left > 0
                ),
                advice=given.text if given is not None else "",
            )
            system, prompt = self._controller.compose_decision(run.request, ask)
            turn = turn.model_copy(
                update={
                    "advice": given,
                    "left": left,
                    "input_sha256": fingerprint(system, prompt),
                }
            )
            asked, sent = await self._decide(
                run, work, number, system, prompt, ask.options
            )
            # A call a ceiling refused was never made: nobody read the
            # mail, the advice or what was left to spend.
            turn = turn.model_copy(
                update={"sent": True}
                if sent
                else {
                    "sent": False,
                    "advice": None,
                    "left": None,
                    "input_sha256": "",
                }
            )
            if asked is None:
                # Nobody chose: what the packer took by rank stands, and
                # the plan goes on in its own order, as in arm C.
                run.take(offer)
                work.turns[-1] = turn.model_copy(
                    update={
                        "kept_ids": ids,
                        "notes": ("no decision: the packer's choice stands",),
                    }
                )
                if not open_numbers:
                    work.end(control.Exit.PLAN_DONE)
                    return
                nxt = _Next(
                    lookup=plan.lookups[open_numbers[0] - 1],
                    origin=control.Origin.PLAN,
                    planned_number=open_numbers[0],
                )
                continue
            decision, notes = control.check_decision(
                asked,
                candidates=ids,
                remaining=open_numbers,
                ran=[one.lookup for one in work.turns],
                may_look_up=lookups_left > 0,
                open_lookups={
                    one: plan.lookups[one - 1] for one in open_numbers
                },
            )
            # The kept mail as the controller read it, in its order.
            # All of it fits: it was offered inside this room.
            offered = {one.message_id: one for one in candidates}
            kept = packing.keep(
                [offered[one] for one in decision.keep], by_id, budget=room
            )
            dropped = [
                packing.Skipped(
                    message_id=one.message_id,
                    rank=one.rank,
                    reason=control.not_kept(number),
                )
                for one in candidates
                if one.message_id not in decision.keep
            ]
            run.take(kept, left=[*offer.skipped, *dropped])
            if states:
                states = control.observe(states, decision.support, self._levels)
            work.turns[-1] = turn.model_copy(
                update={
                    "kept_ids": tuple(one.message_id for one in kept.mails),
                    "kept_by": control.KeptBy.CONTROLLER,
                    "decision": decision,
                    "advised": (
                        control.advised_number(given)
                        if given is not None
                        else None
                    ),
                    "followed": (
                        control.followed(decision, given)
                        if given is not None
                        else None
                    ),
                    "states": states,
                    "notes": notes,
                }
            )
            if decision.step is control.Step.STOP:
                if lookups_left <= 0:
                    # Stop was the only step it was offered. The
                    # ceiling ended the lookups, whatever it answered.
                    work.end(
                        control.Exit.NO_LOOKUP_LEFT,
                        "no lookup was left, so stop was the only step offered"
                        if asked.step is control.Step.STOP
                        else f"the controller asked for step "
                        f"{asked.step.value} and no lookup was left",
                    )
                elif asked.step is control.Step.STOP:
                    work.end(control.Exit.STOPPED, decision.reason)
                else:
                    # It asked for a lookup that could not run: what
                    # code made of it says which and why.
                    work.end(
                        control.Exit.PLAN_DONE,
                        f"the controller asked for step {asked.step.value}: "
                        + "; ".join(notes),
                    )
                return
            if decision.step is control.Step.PLANNED and decision.planned:
                chosen = plan.lookups[decision.planned - 1]
                nxt = _Next(
                    lookup=chosen,
                    origin=control.Origin.PLAN,
                    planned_number=decision.planned,
                    priority=(
                        control.priority(chosen, given.states, self._levels)
                        if given is not None
                        else None
                    ),
                )
            elif decision.new is not None:
                nxt = _Next(
                    lookup=decision.new,
                    origin=control.Origin.NEW,
                    priority=(
                        control.priority(
                            decision.new, given.states, self._levels
                        )
                        if given is not None
                        else None
                    ),
                )
            else:
                # `check_decision` leaves no other case. Stop on it
                # all the same, and say so.
                work.end(
                    control.Exit.STOPPED,
                    "the decision named no lookup to run",
                )
                return

    async def _decide(
        self,
        run: pipeline.Run,
        work: _Work,
        number: int,
        system: str,
        prompt: str,
        options: tuple[str, ...],
    ) -> tuple[control.Decision | None, bool]:
        """One decision call, as the model gave it.

        Returns:
            The decision, or None when there is none, and whether the
            call was made at all. A call that a ceiling refused was
            not: its input reached nobody.
        """
        built = run.parts
        refusal = run.ledger.refuse(
            budgets.Operation.MODEL,
            elapsed_seconds=run.elapsed(),
            name=built.model_name,
            input_tokens=budgets.estimate_tokens(system + prompt),
            output_tokens=self._decision_tokens,
        )
        if refusal is not None:
            work.refused.append(
                f"no decision was allowed after lookup {number} "
                f"({refusal.detail})"
            )
            return None, False
        decided = await self._controller.decide(
            system,
            prompt,
            options=options,
            seconds=_seconds(run),
            # A retry is a request. The writer's is not this call's to use.
            attempts=run.ledger.attempts(
                budgets.Operation.MODEL,
                input_tokens=budgets.estimate_tokens(system + prompt),
                output_tokens=self._decision_tokens,
            ),
        )
        run.steps.append(
            decided.step.model_copy(
                update={
                    "arguments": {
                        **decided.step.arguments,
                        "lookup": number,
                        "input_sha256": fingerprint(system, prompt),
                    }
                }
            )
        )
        run.ledger = run.ledger.charge(
            budgets.Charge(
                step_id=f"decision-{number}",
                kind=budgets.ChargeKind.MODEL,
                name=built.model_name,
                requests=decided.requests,
                input_tokens=decided.step.input_tokens,
                output_tokens=decided.step.output_tokens,
                seconds=decided.step.latency_seconds,
                degraded=decided.decision is None,
                note=decided.detail,
            )
        )
        if decided.decision is None:
            work.degraded.append(
                f"the controller gave no decision after lookup {number} "
                f"({decided.detail})"
            )
        return decided.decision, True
