"""Replays the search and packing of a saved arm run and compares.

    make replay TRACE=runs/<run_id>/trace.json

The saved run is not trusted. Its trigger is searched again on the
database, the found mail is packed again and the writer's input is
composed again. The model is not asked: the saved brief stands in for
its answer. Then these things are checked:

1. Same ranked ids on both paths, same merged list, same spans, same
   memory slice and same writer input (by fingerprint) as the saved run.
2. Every mail the saved brief cites was shown to the writer, as text or
   as the source of a memory claim.
3. Every span shown is the named part of the stored mail, and that
   mail was sent before the cutoff.
4. The saved writer input matches its own fingerprint.
5. For a run that read memory: every claim's source is the named part
   of stored mail from before the cutoff and inside the snapshot.
6. For a run with a controller (arms C to G): the controller's saved
   replies are fed in again. The same lookups must run, offer and keep
   the same mail, the controller must be sent the same input each
   time, and the plan must match the fingerprint taken before the
   first search.

A run on a frozen snapshot is replayed on that snapshot. Its label is
found from what the run recorded, or given with `--snapshot`.

Needs the database (`make db`) and the embedding model for the query.
Writes `evals/replay/<run_id>.json`, or `<run_id>-<label>.json` with
`--label`. Exit code 1 when anything differs.
"""

import argparse
import asyncio
from collections.abc import Sequence
import json
import os
import pathlib
import sys

from utility_driven_rag_agent import agent_cli
from utility_driven_rag_agent.gathering.application import controller
from utility_driven_rag_agent.gathering.application import gathering_service
from utility_driven_rag_agent.gathering.application import pipeline
from utility_driven_rag_agent.gathering.domain import arms
from utility_driven_rag_agent.gathering.domain import control
from utility_driven_rag_agent.gathering.domain import traces
from utility_driven_rag_agent.gathering.infrastructure import (
    controller_adapters,
)
from utility_driven_rag_agent.gathering.infrastructure import estimator_adapters
from utility_driven_rag_agent.gathering.infrastructure import jsonl_mailbox
from utility_driven_rag_agent.gathering.infrastructure import pipeline_adapters
from utility_driven_rag_agent.gathering.infrastructure.postgres import (
    connection,
)
from utility_driven_rag_agent.runtime import settings

_ROOT = pathlib.Path(__file__).resolve().parents[2]
_OUT = _ROOT / "evals" / "replay"


class NoSavedReplyError(Exception):
    """The replayed run asked for a reply the saved run never got.

    The replay has only the replies the model gave. A run that goes
    another way than the saved one, and so asks one more question,
    cannot be replayed further: that it went another way is the finding.
    """


class SavedAnswer:
    """Composes as the real writer does. Answers with the saved brief."""

    def __init__(
        self,
        real: pipeline_adapters.PydanticAIEvidenceWriter,
        saved: traces.Trace,
    ) -> None:
        """Initializes the stand-in with the real composer and the trace."""
        self._real = real
        self._saved = saved

    def compose(
        self,
        request: gathering_service.RunRequest,
        blocks: Sequence[str],
        memory: str = "",
    ) -> tuple[str, str]:
        """Returns the system text and the prompt, as the real writer."""
        return self._real.compose(request, blocks, memory)

    async def write(
        self, system: str, prompt: str, *, seconds: float, attempts: int = 1
    ) -> pipeline.Written:
        """Returns the saved brief. No model is asked."""
        return pipeline.Written(
            brief=self._saved.brief,
            step=traces.TraceStep(
                kind=traces.StepKind.MODEL,
                name=pipeline.WRITER,
                latency_seconds=0.0,
                note="replay: the saved brief, no model call",
            ),
        )


class SavedController:
    """Composes as the real controller does. Answers with the saved replies.

    The replies are the model's own, as the trace holds them, before
    code checked them: the replay checks them again. Each call hands
    back the saved step, so the replayed run is charged what the saved
    one was.
    """

    def __init__(
        self,
        real: controller_adapters.PydanticAIController,
        saved: traces.Trace,
    ) -> None:
        """Initializes the stand-in with the real composer and the trace."""
        self._real = real
        self._plans = [
            one for one in saved.steps if one.name == controller.PLAN
        ]
        self._decisions = [
            one for one in saved.steps if one.name == controller.DECISION
        ]
        charges = saved.pipeline.charges if saved.pipeline is not None else ()
        self._requests = {one.step_id: one.requests for one in charges}
        self._asked = 0

    def compose_plan(
        self, request: gathering_service.RunRequest, memory: str
    ) -> tuple[str, str]:
        """Returns the system text and the prompt, as the real controller."""
        return self._real.compose_plan(request, memory)

    async def plan(
        self, system: str, prompt: str, *, seconds: float, attempts: int = 1
    ) -> controller.Planned:
        """Returns the saved plan. No model is asked."""
        if not self._plans:
            raise NoSavedReplyError("a plan the saved run never asked for")
        step = self._plans.pop(0)
        text = step.result.get("text")
        return controller.Planned(
            plan=(
                control.PlanReply.model_validate_json(text).plan()
                if text
                else None
            ),
            step=step.model_copy(update={"arguments": {}}),
            requests=self._requests.get("plan-1", 1),
            detail=str(step.result.get("error", "")),
        )

    def compose_decision(
        self, request: gathering_service.RunRequest, ask: controller.Ask
    ) -> tuple[str, str]:
        """Returns the system text and the prompt, as the real controller."""
        return self._real.compose_decision(request, ask)

    async def decide(
        self,
        system: str,
        prompt: str,
        *,
        options: Sequence[str],
        seconds: float,
        attempts: int = 1,
    ) -> controller.Decided:
        """Returns the saved decision of this lookup. No model is asked."""
        if not self._decisions:
            raise NoSavedReplyError(
                f"a decision after {self._asked} saved ones: the saved "
                "run stopped asking there"
            )
        self._asked += 1
        step = self._decisions.pop(0)
        text = step.result.get("text")
        number = step.arguments.get("lookup")
        return controller.Decided(
            decision=(
                control.DecisionReply.model_validate_json(text).decision()
                if text
                else None
            ),
            step=step.model_copy(update={"arguments": {}}),
            requests=self._requests.get(f"decision-{number}", 1),
            detail=str(step.result.get("error", "")),
        )


class SavedEstimate:
    """Composes as the real decision model does. Answers with the saved one."""

    def __init__(
        self, real: controller.NeedEstimator, saved: traces.Trace
    ) -> None:
        """Initializes the stand-in with the real composer and the trace."""
        self._real = real
        self._step = next(
            (one for one in saved.steps if one.name == controller.ESTIMATE),
            None,
        )
        charges = saved.pipeline.charges if saved.pipeline is not None else ()
        self._charge = next(
            (one for one in charges if one.step_id == "estimate-1"), None
        )
        steering = saved.pipeline.controller if saved.pipeline else None
        self._estimate = steering.estimate if steering is not None else None

    @property
    def model_name(self) -> str:
        """The real model's name."""
        return self._real.model_name

    @property
    def output_tokens(self) -> int:
        """The real model's output limit."""
        return self._real.output_tokens

    def compose(
        self, request: gathering_service.RunRequest, memory: str
    ) -> str:
        """Returns what the real decision model would be sent."""
        return self._real.compose(request, memory)

    async def estimate(
        self, prompt: str, *, seconds: float
    ) -> controller.Estimated:
        """Returns the saved likelihoods. No model is asked."""
        charge = self._charge
        step = self._step
        return controller.Estimated(
            likelihood=(
                dict(self._estimate.likelihood)
                if self._estimate is not None
                else None
            ),
            step=(
                step.model_copy(update={"arguments": {}})
                if step is not None
                else None
            ),
            requests=charge.requests if charge is not None else 0,
            input_tokens=charge.input_tokens if charge is not None else 0,
            output_tokens=charge.output_tokens if charge is not None else 0,
            seconds=charge.seconds if charge is not None else 0.0,
            batched=bool(step.arguments.get("batched")) if step else False,
            detail=charge.note if charge is not None else "",
        )


def main() -> None:
    """Replays one trace and prints what differs."""
    parser = argparse.ArgumentParser(prog="replay", description=__doc__)
    parser.add_argument("trace", type=pathlib.Path)
    parser.add_argument(
        "--label",
        help="Added to the report's file name, to keep an earlier report.",
    )
    parser.add_argument(
        "--snapshot",
        help="The label of the frozen snapshot the run was made on.",
    )
    arguments = parser.parse_args()
    os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")
    config = settings.load()

    path: pathlib.Path = arguments.trace
    if not path.is_absolute() and not path.is_file():
        path = _ROOT / path
    saved = traces.Trace.model_validate_json(path.read_text("utf-8"))
    record = saved.pipeline
    if record is None:
        print(f"{path} is not a run of an arm: it has no pipeline record.")
        sys.exit(2)

    mailbox = jsonl_mailbox.JsonlMailbox(agent_cli.in_repo(config.mailbox_path))
    sent = record.writer_input
    stand_in = SavedAnswer(
        pipeline_adapters.PydanticAIEvidenceWriter(
            None,
            owner=config.mailbox_owner,
            # A run made with this change under test is replayed with it.
            note_when_nothing_shown=sent is not None
            and pipeline_adapters.NOTHING_SHOWN_NOTE in sent.prompt,
        ),
        saved,
    )
    # The snapshot the run was held to. The label is not in the trace:
    # it is found from the snapshot the run read, or from its mail.
    held = (
        record.searches[0].eligibility.snapshot_ids if record.searches else None
    )
    read = record.memory
    label: str | None = arguments.snapshot
    if label is None and read is not None:
        label = agent_cli.snapshot_label(snapshot_id=read.snapshot_id)
    if label is None and held is not None:
        label = agent_cli.snapshot_label(mail_ids=held)
    try:
        steering = record.controller
        estimate = steering.estimate if steering is not None else None
        agent = agent_cli.build_arm(
            config,
            record.arm,
            writer=stand_in,
            snapshot=label,
            memory_tokens=read.allowance_tokens if read is not None else None,
            # A run made with the change under test is replayed with it.
            quiet_when_nothing_planned=record.memory_withheld is not None,
            controller_calls=(
                SavedController(
                    controller_adapters.PydanticAIController(
                        None, None, owner=config.mailbox_owner
                    ),
                    saved,
                )
                if steering is not None
                else None
            ),
            # Arm F: the saved answer of the decision model, with the
            # real composer, so the input is checked and no model asked.
            estimator=(
                SavedEstimate(
                    estimator_adapters.SystemOneEstimator(
                        config.decision_model,
                        config.ollama_base_url,
                        owner=config.mailbox_owner,
                    ),
                    saved,
                )
                if record.arm is arms.Arm.F
                else None
            ),
            seed=estimate.seed if estimate is not None else None,
        )
    except connection.DatabaseUnavailableError as problem:
        print(f"NO DATABASE: {problem}")
        sys.exit(2)
    except agent_cli.SnapshotError as problem:
        print(f"NO SNAPSHOT: {problem}")
        sys.exit(2)
    request = gathering_service.RunRequest(
        trigger=saved.trigger,
        trigger_message=(
            mailbox.find(saved.trigger_id) if saved.trigger_id else None
        ),
        goal=saved.goal,
        as_of=saved.run.as_of,
        max_steps=saved.run.max_steps,
        time_limit_seconds=saved.run.time_limit_seconds,
    )
    _OUT.mkdir(parents=True, exist_ok=True)
    suffix = f"-{arguments.label}" if arguments.label else ""
    out = _OUT / f"{saved.run_id}{suffix}.json"
    try:
        again = asyncio.run(agent.gather(request)).pipeline
    except NoSavedReplyError as problem:
        # Under the present code the run takes another way than the
        # saved one did. Said as a difference, not as a crash.
        told = f"the replayed run went another way: it asked for {problem}"
        out.write_text(
            json.dumps(
                {
                    "run_id": saved.run_id,
                    "trace": str(path),
                    "database": connection.described(config.database_url),
                    "arm": record.arm.value,
                    "snapshot": label,
                    "checks": {"same search, spans and writer input": [told]},
                    "passed": False,
                },
                indent=2,
            )
            + "\n",
            "utf-8",
        )
        print(f"run     {saved.run_id}, arm {record.arm.value}")
        print("FAIL  same search, spans and writer input")
        print(f"        {told}")
        print(f"report  {out.relative_to(_ROOT)}")
        sys.exit(1)
    assert again is not None

    # Packed is what the packer chose. Shown is what a writer call was
    # really made with: nothing, when a ceiling stopped the writer.
    packed = record.packed.mails if record.packed is not None else ()
    shown = arms.delivered(record)
    sources = read.source_ids if read is not None else ()
    stored = {
        found.id: found
        for found in (
            mailbox.find(one)
            for one in (*(one.message_id for one in packed), *sources)
        )
        if found is not None
    }
    checks = {
        "same search, spans and writer input": arms.differences(record, again),
        "every cited mail was shown": arms.citation_problems(
            saved.brief, record
        ),
        "every span is stored mail from before the cutoff": (
            arms.source_problems(record, stored)
        ),
    }
    if read is not None:
        checks["every memory claim is stored mail from before the cutoff"] = (
            arms.memory_problems(record, stored, held)
        )
    if record.controller is not None:
        checks["the lookups that ran are the plan's and the decisions'"] = (
            control.plan_problems(
                record.controller,
                [one.query for one in record.searches],
                adapts=arms.adapts(record.arm),
            )
        )
    cited = sorted(
        {i for item in saved.brief.evidence for i in item.message_ids}
    )
    fused = [hit for search in record.searches for hit in search.fused]
    report = {
        "run_id": saved.run_id,
        "trace": str(path),
        "database": connection.described(config.database_url),
        "arm": record.arm.value,
        "snapshot": label,
        "memory": (
            {
                "snapshot_id": read.snapshot_id,
                "claims": len(read.slice.entries),
                "tokens": read.tokens,
                "slice_digest": {
                    "saved": read.slice.digest,
                    "replayed": again.memory.slice.digest
                    if again.memory
                    else None,
                },
            }
            if read is not None
            else None
        ),
        "trigger_id": saved.trigger_id,
        "as_of": saved.run.as_of,
        "merged_ids": [hit.message_id for hit in fused],
        "packed_ids": [one.message_id for one in packed],
        "writer_called": record.writer_input is not None,
        "shown_ids": [one.message_id for one in shown],
        "cited_ids": cited,
        "writer_input_sha256": {
            "saved": record.writer_input.sha256
            if record.writer_input
            else None,
            "replayed": again.writer_input.sha256
            if again.writer_input
            else None,
        },
        "checks": checks,
        "passed": not any(checks.values()),
    }
    out.write_text(json.dumps(report, indent=2) + "\n", "utf-8")

    print(f"run     {saved.run_id}, arm {record.arm.value}")
    print(f"merged  {len(fused)} ids, shown {len(shown)}, cited {len(cited)}")
    for name, problems in checks.items():
        print(f"{'OK  ' if not problems else 'FAIL'}  {name}")
        for problem in problems:
            print(f"        {problem}")
    print(f"report  {out.relative_to(_ROOT)}")
    sys.exit(0 if report["passed"] else 1)


if __name__ == "__main__":
    main()
