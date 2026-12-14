"""Composition root for the command line: one trigger in, one brief out.

    make agent CASE=A1
    make agent TRIGGER=m-80a445803f GOAL="What must be known first?"
    make agent TRIGGER="Did commercial settle with Sithe?" AS_OF=2002-06-10

    make agent ARM=A CASE=A1
    make agent ARM=B CASE=A1 SNAPSHOT=dev-500-v7

Needs nothing running except the model (Ollama, unless LLM_MODEL=test).
An arm of the shared pipeline (`ARM=`) also needs the database: `make db`,
then `make ingest` once.
Like `api.py` and `worker.py`, this file builds the adapters and hands them
to the use case. Nothing imports it.
"""

import asyncio
from collections.abc import Callable, Sequence
import datetime
import gzip
import json
import os
import pathlib
import sys
import time

from utility_driven_rag_agent.gathering.application import controller
from utility_driven_rag_agent.gathering.application import extraction
from utility_driven_rag_agent.gathering.application import gathering_service
from utility_driven_rag_agent.gathering.application import memory_store
from utility_driven_rag_agent.gathering.application import pipeline
from utility_driven_rag_agent.gathering.application import utility_loop
from utility_driven_rag_agent.gathering.domain import arms
from utility_driven_rag_agent.gathering.domain import budgets
from utility_driven_rag_agent.gathering.domain import grading
from utility_driven_rag_agent.gathering.domain import mail
from utility_driven_rag_agent.gathering.domain import memory
from utility_driven_rag_agent.gathering.domain import scoring
from utility_driven_rag_agent.gathering.domain import snapshots
from utility_driven_rag_agent.gathering.infrastructure import agents
from utility_driven_rag_agent.gathering.infrastructure import case_files
from utility_driven_rag_agent.gathering.infrastructure import claim_adapters
from utility_driven_rag_agent.gathering.infrastructure import (
    controller_adapters,
)
from utility_driven_rag_agent.gathering.infrastructure import embedding_index
from utility_driven_rag_agent.gathering.infrastructure import estimator_adapters
from utility_driven_rag_agent.gathering.infrastructure import jsonl_mailbox
from utility_driven_rag_agent.gathering.infrastructure import memory_adapters
from utility_driven_rag_agent.gathering.infrastructure import pipeline_adapters
from utility_driven_rag_agent.gathering.infrastructure import reference_search
from utility_driven_rag_agent.gathering.infrastructure import search_controls
from utility_driven_rag_agent.gathering.infrastructure import trace_files
from utility_driven_rag_agent.gathering.infrastructure import utility_adapters
from utility_driven_rag_agent.gathering.infrastructure.postgres import (
    connection,
)
from utility_driven_rag_agent.gathering.infrastructure.postgres import (
    memory_store as postgres_memory,
)
from utility_driven_rag_agent.gathering.infrastructure.postgres import search
from utility_driven_rag_agent.gathering.interface import console
from utility_driven_rag_agent.runtime import settings

# backend/src/utility_driven_rag_agent/agent_cli.py -> the repo root.
_REPO = pathlib.Path(__file__).resolve().parents[3]

BASELINE = "baseline"
UTILITY = "utility"
AGENT_KINDS = (BASELINE, UTILITY)
# The arms of the shared pipeline that can be run, by their letter.
ARMS = tuple(arm.value for arm in arms.Arm)
# The development case sets by name. `all` is the 17 cases the arms were
# built on. `dev_extra` is the new cases the split joined to them.
GOLDEN = "golden"
SEARCH_HARD = "search_hard"
ALL_CASES = "all"
DEV_EXTRA = "dev_extra"
CASE_SETS = (GOLDEN, SEARCH_HARD, ALL_CASES, DEV_EXTRA)
# Not a development set: the cases nobody tunes on. Only the eval
# runner takes it, once (`scripts/run_evals.py`).
HELD_OUT = "held_out"


def in_repo(path: str) -> pathlib.Path:
    """Resolves a path from settings. Relative means from the repo root."""
    found = pathlib.Path(path)
    return found if found.is_absolute() else _REPO / found


# Packed copies of the traces behind the reported result files. A run
# writes its trace under `runs/`, which is not part of the repo, so a
# copy of the repo has only these.
PACKED_TRACES = "evals/traces"


def saved_trace(path: str) -> pathlib.Path:
    """Where the trace of a saved run is, unpacked first when needed.

    A results file names each trace by the path it was written to. On
    another machine, or in a copy of the repo, that file is not there.
    Then the packed copy, if one was kept, is unpacked to
    `runs/<run id>/trace.json` of this repo.

    Args:
        path: A row's `trace_path`.

    Returns:
        The trace file. It may not exist: no run and no packed copy.
    """
    found = in_repo(path)
    if found.is_file():
        return found
    run_id = pathlib.PurePath(path).parent.name
    packed = _REPO / PACKED_TRACES / f"{run_id}.json.gz"
    if not packed.is_file():
        return found
    unpacked = _REPO / "runs" / run_id / "trace.json"
    if not unpacked.is_file():
        unpacked.parent.mkdir(parents=True, exist_ok=True)
        unpacked.write_bytes(gzip.decompress(packed.read_bytes()))
    return unpacked


def pack_trace(path: str) -> pathlib.Path | None:
    """Keeps a packed copy of one saved trace in the repo.

    Args:
        path: A row's `trace_path`.

    Returns:
        The packed copy, or None when the trace is not on disk.
    """
    found = saved_trace(path)
    if not found.is_file():
        return None
    packed = _REPO / PACKED_TRACES / f"{found.parent.name}.json.gz"
    packed.parent.mkdir(parents=True, exist_ok=True)
    # No time in the header: the same trace packs to the same bytes.
    packed.write_bytes(gzip.compress(found.read_bytes(), mtime=0))
    return packed


class SnapshotError(Exception):
    """A frozen snapshot could not be used as its manifest names it."""


def frozen_snapshot(
    store: memory_store.MemoryStore, label: str
) -> tuple[snapshots.Info, tuple[str, ...]]:
    """The stored snapshot that a manifest in `evals/snapshots` names.

    The manifest is the record of what was frozen and reviewed. A run
    uses the snapshot only when the database holds it under the same
    digest and over the same mail.

    Returns:
        The snapshot's header and the ids of its mail.

    Raises:
        SnapshotError: No such manifest, or the database holds no such
            snapshot, or another one than the manifest says.
    """
    path = in_repo(f"evals/snapshots/{label}.json")
    if not path.is_file():
        raise SnapshotError(f"No snapshot manifest {path}.")
    manifest = json.loads(path.read_text("utf-8"))
    key: str = manifest["snapshot_id"]
    info = store.find(key)
    if info is None:
        raise SnapshotError(
            f"Snapshot {key} ({label}) is not in this database. Put it "
            "there with `make snapshot-load FILE=...`."
        )
    ids = store.mail_ids(key)
    if info.digest != manifest["digest"] or sorted(ids) != sorted(
        manifest["mail_ids"]
    ):
        raise SnapshotError(
            f"Snapshot {key} ({label}) in this database is not the one "
            "its manifest names: the digest or the mail differs."
        )
    return info, ids


def snapshot_label(
    *, snapshot_id: str | None = None, mail_ids: Sequence[str] | None = None
) -> str | None:
    """The label of the manifest that names a snapshot, or its mail.

    A saved run records the snapshot it read and the mail its search
    was held to, not the label. This finds the label again, to replay
    the run. Several snapshots can hold the same mail under different
    compilers: asked by mail alone, the first label in name order is
    given, which is the same mail for a search.
    """
    wanted = sorted(mail_ids) if mail_ids is not None else None
    for path in sorted(in_repo("evals/snapshots").glob("*.json")):
        if path.name.endswith(".plan.json") or "-check-" in path.name:
            continue
        manifest = json.loads(path.read_text("utf-8"))
        if "snapshot_id" not in manifest or "mail_ids" not in manifest:
            continue
        if snapshot_id is not None and manifest["snapshot_id"] != snapshot_id:
            continue
        if wanted is not None and sorted(manifest["mail_ids"]) != wanted:
            continue
        return str(manifest["label"])
    return None


def stored_mail(config: settings.Settings) -> dict[str, mail.Message]:
    """Every mail of the mailbox file by id, to grade a run against."""
    mailbox = jsonl_mailbox.JsonlMailbox(in_repo(config.mailbox_path))
    return {message.id: message for message in mailbox.all_messages()}


def build_arm(
    config: settings.Settings,
    arm: arms.Arm,
    *,
    snapshot_ids: Sequence[str] | None = None,
    writer: pipeline.EvidenceWriter | None = None,
    ceilings: budgets.Ceilings | None = None,
    contexts: budgets.ContextLimits | None = None,
    snapshot: str | None = None,
    memory_tokens: int | None = None,
    controller_calls: controller.Controller | None = None,
    estimator: controller.NeedEstimator | None = None,
    seed: int | None = None,
    control: search_controls.Control | None = None,
    quiet_when_nothing_planned: bool = False,
    note_when_nothing_shown: bool = False,
) -> gathering_service.GatheringAgent:
    """Builds one arm of the shared pipeline on the database.

    The connection is read-only: a run can search source mail and
    cannot change it.

    Args:
        config: The loaded settings.
        arm: Which arm.
        snapshot_ids: When set, the only mail a run can find.
        writer: Stands in for the model's writer, to replay a saved run.
        ceilings: Other limits than the common ones, to check a stop.
        contexts: Other context sizes than the models' own, likewise.
        snapshot: The label of a frozen memory snapshot. The search is
            held to its mail, and an arm that reads memory reads its
            claims. So two arms on one label see the same mail.
        memory_tokens: The most evidence tokens the memory may take.
            Default: `pipeline.MEMORY_TOKENS`.
        controller_calls: For arms C to G: stands in for the model's
            controller, to replay a saved run.
        estimator: For arm F: stands in for the decision model. Default:
            `DECISION_MODEL` asked live, once per run.
        seed: For arm G: the seed of its likelihoods. Default: the
            `ADVICE_SEED` setting.
        control: Weakens the search or the writer on purpose, to check
            that the graders notice. Never set for an arm that is
            compared.
        quiet_when_nothing_planned: For arms C to G: a change under
            test. A plan of no lookup also keeps memory from the
            writer. Off for the arms as they are compared.
        note_when_nothing_shown: A change under test. A writer shown
            no mail and no memory is told the trigger is not evidence.
            Off for the arms as they are compared.

    Raises:
        connection.DatabaseUnavailableError: Nothing answers at
            `DATABASE_URL`. Start it with `make db`.
        SnapshotError: The snapshot cannot be used, or the arm reads
            memory and no snapshot was named.
    """
    slices: pipeline.MemorySlices | None = None
    if snapshot is not None:
        store = postgres_memory.PostgresMemoryStore(
            connection.connect(config.database_url, read_only=True)
        )
        info, ids = frozen_snapshot(store, snapshot)
        if snapshot_ids is None:
            snapshot_ids = ids
        if arms.reads_memory(arm):
            slices = memory_adapters.SnapshotSlices(
                store,
                info,
                mailbox=config.mailbox_name,
                access_scopes=(config.access_scope,),
                ignored=ignored_keys(config),
            )
    elif arms.reads_memory(arm):
        raise SnapshotError(
            f"Arm {arm.value} reads memory: name a frozen snapshot, such "
            "as SNAPSHOT=dev-500-v7."
        )
    _, write_model, model_name = agents.build_models(
        config.llm_model, config.ollama_base_url
    )
    if arm is arms.Arm.F:
        if estimator is None:
            estimator = estimator_adapters.SystemOneEstimator(
                config.decision_model,
                config.ollama_base_url,
                owner=config.mailbox_owner,
            )
        # The decision model reads less than the writer: a request
        # that does not fit it is refused before it is sent.
        given = contexts or budgets.ContextLimits()
        contexts = given.model_copy(
            update={
                "by_name": {
                    estimator.model_name: config.decision_context_tokens,
                    **given.by_name,
                }
            }
        )
    real_search: pipeline.MailSearch = search.PostgresMailSearch(
        connection.connect(config.database_url, read_only=True),
        embedding_model=config.embed_model,
    )
    if writer is None:
        writer = pipeline_adapters.PydanticAIEvidenceWriter(
            write_model,
            owner=config.mailbox_owner,
            note_when_nothing_shown=note_when_nothing_shown,
        )
        if control is search_controls.Control.BARE_WRITER:
            writer = search_controls.BareWriter(writer)
    built = pipeline.parts(
        arm=arm,
        search=(
            search_controls.WeakenedSearch(real_search, control)
            if control is not None and control.weakens_search
            else real_search
        ),
        embedder=reference_search.build_embedder(
            config.embed_model, config.ollama_base_url
        ),
        writer=writer,
        clock=utility_adapters.MonotonicClock(),
        mailbox=config.mailbox_name,
        access_scopes=(config.access_scope,),
        model_name=model_name,
        embedding_model=config.embed_model,
        write_output_tokens=agents.WRITE_OUTPUT_TOKENS,
        snapshot_ids=snapshot_ids,
        ceilings=ceilings,
        contexts=contexts,
        memory=slices,
        memory_tokens=(
            pipeline.MEMORY_TOKENS if memory_tokens is None else memory_tokens
        ),
    )
    if not arms.has_controller(arm):
        return pipeline.PipelineAgent.from_parts(built)
    if controller_calls is None:
        plan_model, decide_model = controller_adapters.build_models(
            config.llm_model, config.ollama_base_url
        )
        controller_calls = controller_adapters.PydanticAIController(
            plan_model, decide_model, owner=config.mailbox_owner
        )
    # The advice uses the frozen numbers of the older scorer: what a
    # miss costs, and what low, medium and high mean.
    numbers = scoring.ScoringConfig()
    return controller.ControllerAgent(
        built=built,
        controller=controller_calls,
        miss_cost=numbers.miss_cost,
        level_likelihood=numbers.level_likelihood,
        estimator=estimator,
        seed=config.advice_seed if seed is None else seed,
        quiet_when_nothing_planned=quiet_when_nothing_planned,
    )


def build_agent(
    config: settings.Settings,
    mailbox: jsonl_mailbox.JsonlMailbox,
    agent: str,
    events: gathering_service.EventSink | None = None,
) -> gathering_service.GatheringAgent:
    """Builds one of the two older agents on the model from the settings.

    Args:
        config: The loaded settings.
        mailbox: The mail the agent searches.
        agent: "baseline" or "utility".
        events: Where the agent reports its steps while a run goes on.

    Raises:
        ValueError: `agent` is neither of the two.
    """
    if agent == BASELINE:
        gather_model, write_model, model_name = agents.build_models(
            config.llm_model, config.ollama_base_url
        )
        return agents.PydanticAIGatherer(
            mailbox,
            gather_model=gather_model,
            write_model=write_model,
            model_name=model_name,
            owner=config.mailbox_owner,
            events=events,
        )
    if agent == UTILITY:
        read_model, write_model, model_name = utility_adapters.build_models(
            config.llm_model, config.ollama_base_url
        )
        owner = config.mailbox_owner
        return utility_loop.UtilityAgent(
            owner=owner,
            reader=utility_adapters.PydanticAIReader(read_model, owner=owner),
            lookups=utility_adapters.MailboxLookups(mailbox),
            writer=utility_adapters.PydanticAIWriter(write_model, owner=owner),
            clock=utility_adapters.MonotonicClock(),
            config=scoring.ScoringConfig(),
            model_name=model_name,
            events=events,
        )
    raise ValueError(f"No agent {agent!r}. Use one of {AGENT_KINDS}.")


def ignored_keys(config: settings.Settings) -> memory.Keys:
    """The keys that link nothing in memory, from the settings.

    The owner's address and name and the owner's company are on nearly
    every mail of the mailbox, so sharing one of them says nothing.
    """
    return memory.Keys(
        addresses=(config.mailbox_owner,),
        people=tuple(config.mailbox_owner_names.split(",")),
        organizations=tuple(config.mailbox_owner_organizations.split(",")),
    )


def build_compiler(config: settings.Settings) -> extraction.Compiler:
    """Builds the claim compiler on the model from the settings."""
    extract_model, link_model, _ = claim_adapters.build_models(
        config.llm_model, config.ollama_base_url
    )
    return extraction.Compiler(
        claim_adapters.PydanticAIExtractor(extract_model),
        claim_adapters.PydanticAILinker(link_model),
        owner=config.mailbox_owner,
        mailbox=config.mailbox_name,
        access_scope=config.access_scope,
        ignored=ignored_keys(config),
    )


def build_reference_search(
    config: settings.Settings, mailbox: jsonl_mailbox.JsonlMailbox
) -> reference_search.ReferenceSearch:
    """Builds the plain-search yardstick: text ranks and semantic ranks.

    The semantic ranks need the index `make index` writes. Without one for
    this model and this mailbox file, only text ranks are given.
    """
    path = in_repo(config.mailbox_path)
    return reference_search.ReferenceSearch(
        mailbox,
        embedder=reference_search.build_embedder(
            config.embed_model, config.ollama_base_url
        ),
        index=embedding_index.load(
            in_repo(config.index_dir),
            model=config.embed_model,
            checksum=embedding_index.checksum_of(path),
        ),
    )


def build_service(
    config: settings.Settings,
    *,
    agent: str | None = None,
    arm: str | None = None,
    max_steps: int | None = None,
    time_limit_seconds: float | None = None,
    snapshot: str | None = None,
    memory_tokens: int | None = None,
    writer: pipeline.EvidenceWriter | None = None,
    estimator: controller.NeedEstimator | None = None,
    control: search_controls.Control | None = None,
    quiet_when_nothing_planned: bool = False,
    note_when_nothing_shown: bool = False,
) -> gathering_service.GatheringService:
    """Builds the gathering use case with its real adapters.

    Args:
        config: The loaded settings.
        agent: "baseline" or "utility". Overrides `AGENT_KIND`.
        arm: A letter of `ARMS`. Runs that arm of the shared pipeline
            in place of an older agent. Its limits are the pipeline's
            ceilings, not `AGENT_MAX_STEPS` and the time setting.
        max_steps: Overrides `AGENT_MAX_STEPS` for this process.
        time_limit_seconds: Overrides `AGENT_TIME_LIMIT_SECONDS`.
        snapshot: For an arm: the label of a frozen memory snapshot.
        memory_tokens: For an arm that reads memory: its share of the
            evidence tokens.
        writer: For an arm: stands in for the model's writer.
        estimator: For arm F: stands in for the decision model, such
            as the answers of a batch made before the runs.
        control: For an arm: weakens its search or its writer on
            purpose.
        quiet_when_nothing_planned: For arms C to G: a change under
            test, see `build_arm`.
        note_when_nothing_shown: For an arm: a change under test, see
            `build_arm`.
    """
    mailbox = jsonl_mailbox.JsonlMailbox(in_repo(config.mailbox_path))
    sink = trace_files.FileTraceSink(in_repo(config.runs_dir))
    if arm is not None:
        ceilings = budgets.Ceilings()
        return gathering_service.GatheringService(
            mailbox,
            build_arm(
                config,
                arms.Arm(arm),
                snapshot=snapshot,
                memory_tokens=memory_tokens,
                writer=writer,
                estimator=estimator,
                control=control,
                quiet_when_nothing_planned=quiet_when_nothing_planned,
                note_when_nothing_shown=note_when_nothing_shown,
            ),
            sink,
            max_steps=max_steps or ceilings.model_requests,
            time_limit_seconds=time_limit_seconds or ceilings.elapsed_seconds,
        )
    return gathering_service.GatheringService(
        mailbox,
        build_agent(config, mailbox, agent or config.agent_kind),
        sink,
        max_steps=max_steps or config.agent_max_steps,
        time_limit_seconds=(
            time_limit_seconds or config.agent_time_limit_seconds
        ),
    )


# The most one request of a batch may take with the model loaded, and
# the most the request that loads it may take.
DECISION_SECONDS = 60.0
DECISION_STARTUP_SECONDS = 240.0


async def decision_batch(
    config: settings.Settings,
    cases: Sequence[grading.Case],
    *,
    snapshot: str | None,
    memory_tokens: int | None = None,
    repetition: int = 1,
    tell: Callable[[str], None] | None = None,
) -> estimator_adapters.Batch:
    """Asks the decision model about every case, before any arm F run.

    One request per case (ADR-1217-2007), each for the input the run
    of that case composes: the same trigger, goal, cutoff and memory
    slice. The model is loaded by one small request first, so that its
    startup is measured apart and no case is charged for it. The last
    request unloads it, so the writer's model has the machine again.

    Args:
        config: The loaded settings.
        cases: The cases to ask about.
        snapshot: The frozen memory snapshot the runs will read.
        memory_tokens: Memory's share of the evidence, as for the runs.
        repetition: Which repetition of the experiment this batch is for.
        tell: Called with one line per case.

    Raises:
        connection.DatabaseUnavailableError: See `build_arm`.
        SnapshotError: See `build_arm`.
    """
    live = estimator_adapters.SystemOneEstimator(
        config.decision_model,
        config.ollama_base_url,
        owner=config.mailbox_owner,
    )
    agent = build_arm(
        config,
        arms.Arm.F,
        snapshot=snapshot,
        memory_tokens=memory_tokens,
        estimator=live,
    )
    if not isinstance(agent, controller.ControllerAgent):
        raise TypeError("Arm F is built as a controller agent.")
    service = build_service(
        config,
        arm=arms.Arm.F.value,
        snapshot=snapshot,
        memory_tokens=memory_tokens,
        estimator=live,
    )
    digest, version = estimator_adapters.model_facts(
        config.ollama_base_url, config.decision_model
    )
    started_at = datetime.datetime.now(datetime.UTC)
    started = time.perf_counter()
    startup_seconds, problem = await live.warm_up(
        seconds=DECISION_STARTUP_SECONDS
    )
    if tell is not None:
        tell(
            f"decision model {config.decision_model}: loaded in "
            f"{startup_seconds:.1f} s" + (f" ({problem})" if problem else "")
        )
    entries: list[estimator_adapters.Entry] = []
    for index, case in enumerate(cases):
        request = service.prepare(
            case.trigger_id, goal=case.goal, as_of=case.as_of
        ).request
        memory_digest: str | None = None
        try:
            prompt, memory_digest = agent.decision_input(request)
        except pipeline.StoppedError as stopped:
            prompt = ""
            got = controller.Estimated(
                likelihood=None,
                detail=f"not sent: {stopped.outcome.stop_detail}",
            )
        else:
            refusal = agent.decision_refusal(prompt)
            if refusal is not None:
                got = controller.Estimated(
                    likelihood=None, detail=f"not sent: {refusal}"
                )
            else:
                got = await live.estimate(
                    prompt,
                    seconds=DECISION_SECONDS,
                    keep_alive=0 if index == len(cases) - 1 else None,
                )
        entries.append(
            estimator_adapters.Entry(
                case_id=case.case_id,
                trigger_id=case.trigger_id,
                as_of=request.as_of,
                binding=estimator_adapters.binding(
                    prompt,
                    as_of=request.as_of,
                    model=config.decision_model,
                    model_digest=digest,
                    repetition=repetition,
                ),
                input_sha256=controller.fingerprint(prompt),
                memory_digest=memory_digest,
                likelihood=got.likelihood,
                detail=got.detail,
                requests=got.requests,
                input_tokens=got.input_tokens,
                output_tokens=got.output_tokens,
                seconds=got.seconds,
            )
        )
        if tell is not None:
            said = (
                " ".join(
                    f"{kind.value} {value:.2f}"
                    for kind, value in got.likelihood.items()
                )
                if got.likelihood is not None
                else f"NO ANSWER: {got.detail}"
            )
            tell(
                f"  {case.case_id:5} {got.input_tokens:6} tokens "
                f"{got.seconds:6.2f} s  {said}"
            )
    return estimator_adapters.Batch(
        model=config.decision_model,
        model_digest=digest,
        ollama_version=version,
        context_tokens=config.decision_context_tokens,
        snapshot=snapshot,
        repetition=repetition,
        started_at=started_at.isoformat(timespec="seconds"),
        startup_seconds=round(startup_seconds, 3),
        wall_seconds=round(time.perf_counter() - started, 3),
        entries=tuple(entries),
    )


def case_files_of(
    config: settings.Settings, case_set: str
) -> tuple[pathlib.Path, ...]:
    """The files of a case set, in the order they are run."""
    golden = in_repo(config.cases_path)
    hard = in_repo(config.search_hard_cases_path)
    return {
        GOLDEN: (golden,),
        SEARCH_HARD: (hard,),
        ALL_CASES: (golden, hard),
        DEV_EXTRA: (in_repo(config.dev_extra_cases_path),),
        HELD_OUT: (in_repo(config.held_out_cases_path),),
    }[case_set]


def load_cases(
    config: settings.Settings, case_set: str = ALL_CASES
) -> list[grading.Case]:
    """The cases of a set: 12 golden, 5 search-hard, all 17, or a later one.

    A set whose file is not there yet has no cases.

    `make agent CASE=` and `make evals` both read cases through this, so
    one case id means the same trigger, goal and cutoff in both.
    """
    return [
        case
        for path in case_files_of(config, case_set)
        for case in case_files.load_cases(path)
    ]


def find_case(config: settings.Settings, case_id: str) -> grading.Case | None:
    """One development case by its id, or None."""
    for case in load_cases(config):
        if case.case_id == case_id:
            return case
    return None


def main() -> None:
    """Runs one trigger and prints the brief and the trace."""
    arguments = console.parse(sys.argv[1:])
    # Pydantic AI prints a banner on the first run unless told not to.
    os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")
    config = settings.load()

    trigger: str = arguments.trigger or ""
    goal: str | None = arguments.goal
    as_of: str | None = arguments.as_of
    if arguments.case:
        case = find_case(config, arguments.case)
        if case is None:
            known = ", ".join(one.case_id for one in load_cases(config))
            print(f"No case {arguments.case!r}. The cases are: {known}.")
            sys.exit(2)
        trigger = case.trigger_id
        goal = goal or case.goal
        as_of = as_of or case.as_of

    if config.llm_model == "test":
        print(
            "WARNING: LLM_MODEL is 'test'. This is the FAKE model: no "
            "network, canned answers. Set LLM_MODEL in .env for a real run."
        )
    try:
        service = build_service(
            config,
            agent=arguments.agent,
            arm=arguments.arm,
            max_steps=arguments.max_steps,
            time_limit_seconds=arguments.time_limit,
            snapshot=arguments.snapshot,
            memory_tokens=arguments.memory_tokens,
        )
    except connection.DatabaseUnavailableError as problem:
        print(f"NO DATABASE: {problem}")
        print("Start it with `make db`, then run `make ingest` once.")
        sys.exit(2)
    except SnapshotError as problem:
        print(f"NO SNAPSHOT: {problem}")
        sys.exit(2)
    result = asyncio.run(service.run(trigger, goal=goal, as_of=as_of))
    print(console.render(result))
    sys.exit(1 if result.trace.run.stop_reason.value == "error" else 0)


if __name__ == "__main__":
    main()
