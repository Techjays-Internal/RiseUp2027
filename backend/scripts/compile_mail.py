"""Compiles mail into claims, saving as it goes (roadmap step 2).

    cd backend && uv run python scripts/compile_mail.py run --sample 100
    cd backend && uv run python scripts/compile_mail.py run --pilot
    cd backend && uv run python scripts/compile_mail.py run --all
    cd backend && uv run python scripts/compile_mail.py run --plan FILE
    cd backend && uv run python scripts/compile_mail.py check

`run` reads the chosen mails with the model from the settings and links
changes. `--plan` takes the mails a snapshot plan lists
(`scripts/memory_snapshot.py plan`). Work is kept under
`MEMORY_PATH/<compiler version>/`. A mail already read with the same text
and compiler version is skipped, so a stopped run goes on where it
stopped: run the same command again.

Each run writes a report to `evals/compilation/`. The report holds
counts, times and message ids. It holds no mail text.

`check` reads nothing new. It rechecks every stored claim: its id, that
its span is the text it quotes, its time, and that its links point at
earlier claims.
"""

import argparse
import asyncio
import datetime
import json
import pathlib
import statistics
import sys

from utility_driven_rag_agent import agent_cli
from utility_driven_rag_agent.gathering.application import compilation
from utility_driven_rag_agent.gathering.application import extraction
from utility_driven_rag_agent.gathering.domain import mail
from utility_driven_rag_agent.gathering.domain import memory
from utility_driven_rag_agent.gathering.domain import pilot
from utility_driven_rag_agent.gathering.domain import sampling
from utility_driven_rag_agent.gathering.infrastructure import compile_files
from utility_driven_rag_agent.gathering.infrastructure import jsonl_mailbox
from utility_driven_rag_agent.gathering.infrastructure import utility_adapters
from utility_driven_rag_agent.runtime import settings

_ROOT = pathlib.Path(__file__).resolve().parents[2]
_REPORTS = _ROOT / "evals" / "compilation"
_PILOT = _ROOT / "evals" / "pilot" / "reference.json"
# The sample that times the compiler. Fixed, so a rerun resumes it.
SAMPLE_SEED = 20261218


def _pilot_ids() -> list[str]:
    reference = pilot.Reference.model_validate_json(_PILOT.read_text("utf-8"))
    return [message.id for message in reference.messages]


def _choose(
    arguments: argparse.Namespace, messages: list[mail.Message]
) -> tuple[list[mail.Message], dict[str, object]]:
    by_id = {message.id: message for message in messages}
    if arguments.all:
        chosen = messages
        how: dict[str, object] = {"selection": "all"}
    elif arguments.pilot:
        chosen = [by_id[message_id] for message_id in _pilot_ids()]
        how = {"selection": "pilot"}
    elif arguments.ids:
        chosen = [by_id[message_id] for message_id in arguments.ids.split(",")]
        how = {"selection": "ids"}
    elif arguments.plan:
        plan = json.loads(pathlib.Path(arguments.plan).read_text("utf-8"))
        chosen = [by_id[member["message_id"]] for member in plan["members"]]
        how = {
            "selection": "plan",
            "plan": plan["label"],
            "ids_sha256": plan["ids_sha256"],
        }
    else:
        # Mail the compiler's prompt was never revised against.
        seen = set(_pilot_ids())
        pool = [message for message in messages if message.id not in seen]
        chosen = sampling.representative(
            pool, arguments.sample, seed=SAMPLE_SEED
        )
        groups = sampling.strata(pool)
        picked = sampling.strata(chosen)
        how = {
            "selection": "sample",
            "seed": SAMPLE_SEED,
            "pool": len(pool),
            "excluded": "the 20 pilot mails",
            "length_bounds_chars": list(sampling.LENGTH_BOUNDS),
            "thread_bounds_mails": list(sampling.THREAD_BOUNDS),
            # Thread sizes are counted inside the pool and inside the
            # sample, so the two columns are not on the same footing.
            "pool_by_length_bucket": _by_length(groups),
            "sample_by_length_bucket": _by_length(picked),
        }
    chosen = sorted(chosen, key=lambda message: (message.sent_at, message.id))
    if arguments.limit:
        chosen = chosen[: arguments.limit]
        how["limit"] = arguments.limit
    return chosen, how


def _by_length(
    groups: dict[tuple[int, int], list[mail.Message]],
) -> dict[str, int]:
    counts: dict[str, int] = {}
    for (length, _), found in sorted(groups.items()):
        counts[str(length)] = counts.get(str(length), 0) + len(found)
    return counts


def _progress(
    number: int, total: int, found: extraction.Compiled, reused: bool
) -> None:
    seconds = sum(call.seconds for call in found.calls)
    state = "reused" if reused else ("FAILED" if found.failed else "ok")
    print(
        f"{number:>5}/{total}  {found.message_id}  {state:<6}  "
        f"{len(found.claims)} kept  {len(found.rejected)} dropped  "
        f"{seconds:5.1f} s",
        flush=True,
    )


async def _run(arguments: argparse.Namespace) -> None:
    config = settings.load()
    if config.llm_model == "test":
        print("WARNING: LLM_MODEL is 'test', the FAKE model. No facts.")
    mailbox = jsonl_mailbox.JsonlMailbox(agent_cli.in_repo(config.mailbox_path))
    messages = mailbox.all_messages()
    chosen, how = _choose(arguments, messages)
    store = compile_files.FileCompileStore(
        agent_cli.in_repo(config.memory_path)
    )
    version = extraction.COMPILER_VERSION
    started = datetime.datetime.now(datetime.UTC)
    print(
        f"{len(chosen)} mails, compiler {version}, model {config.llm_model}, "
        f"store {store.folder(version)}",
        flush=True,
    )
    report = await compilation.compile_batch(
        chosen,
        agent_cli.build_compiler(config),
        store,
        clock=utility_adapters.MonotonicClock(),
        progress=_progress,
    )
    # Per-mail model seconds of what this run read, from the store.
    by_id = compilation.latest(store.extracted(version))
    read_now = [
        sum(call.seconds for call in by_id[message.id].calls)
        for message in chosen
        if message.id in by_id and not by_id[message.id].failed
    ]
    stored = compilation.assemble(
        version, store.extracted(version), store.links(version)
    )
    spread = (
        {
            "median": round(statistics.median(read_now), 2),
            "p90": round(sorted(read_now)[int(0.9 * (len(read_now) - 1))], 2),
            "max": round(max(read_now), 2),
        }
        if read_now
        else {}
    )
    summary = {
        "started_at": f"{started:%Y-%m-%dT%H:%M:%SZ}",
        "label": arguments.label,
        "model": config.llm_model,
        "fake_model": config.llm_model == "test",
        "mailbox": config.mailbox_name,
        "mailbox_messages": len(messages),
        "store": str(store.folder(version).relative_to(_ROOT)),
        "chosen": how,
        "report": report.model_dump(mode="json"),
        "seconds_per_completed": report.seconds_per_completed,
        "model_seconds_per_mail_of_selection": spread,
        "stored_after_run": {
            "messages": len(stored.message_ids),
            "claims": len(stored.claims),
            "aliases": len(stored.aliases),
        },
        "message_ids": [message.id for message in chosen],
    }
    _REPORTS.mkdir(parents=True, exist_ok=True)
    name = f"{started:%Y%m%dT%H%M%SZ}-{arguments.label}.json"
    (_REPORTS / name).write_text(json.dumps(summary, indent=2) + "\n", "utf-8")
    print()
    print(f"report             evals/compilation/{name}")
    print(
        f"read               {report.completed} completed, "
        f"{report.reused} reused, {report.failed} failed of {report.asked}"
    )
    print(
        f"claims             {report.claims} kept, {report.rejected} dropped, "
        f"{report.without_claims} mails with none"
    )
    print(
        f"links              {report.marked} marked, {report.links_asked} "
        f"asked, {report.links_reused} reused, {report.links_made} made"
    )
    print(
        f"model              {report.requests} requests "
        f"({report.retries} retries), {report.input_tokens} in, "
        f"{report.output_tokens} out"
    )
    per_mail = report.seconds_per_completed
    print(
        f"time               {report.wall_seconds:.1f} s wall, "
        + (
            f"{per_mail:.2f} s per completed mail"
            if per_mail
            else "no new mail"
        )
    )
    if report.failed:
        print(f"FAILED             {', '.join(report.failed_ids)}")
        sys.exit(1)


def _check() -> None:
    config = settings.load()
    mailbox = jsonl_mailbox.JsonlMailbox(agent_cli.in_repo(config.mailbox_path))
    messages = {message.id: message for message in mailbox.all_messages()}
    store = compile_files.FileCompileStore(
        agent_cli.in_repo(config.memory_path)
    )
    version = extraction.COMPILER_VERSION
    saved = compilation.latest(store.extracted(version))
    stored = compilation.assemble(
        version, store.extracted(version), store.links(version)
    )
    by_id = {claim.claim_id: claim for claim in stored.claims}
    broken = [
        (claim.claim_id, problems)
        for claim in stored.claims
        if (problems := pilot.claim_problems(claim, messages, by_id))
    ]
    stale = [
        message_id
        for message_id, found in saved.items()
        if message_id not in messages
        or found.source_hash != memory.source_hash(messages[message_id])
    ]
    failed = [one.message_id for one in saved.values() if one.failed]
    print(f"compiler           {version}")
    print(f"mails stored       {len(saved)} ({len(failed)} failed)")
    print(f"mails out of date  {len(stale)}")
    print(f"claims             {len(stored.claims)}")
    print(f"duplicate ids      {len(stored.claims) - len(by_id)}")
    print(
        f"valid references   {len(stored.claims) - len(broken)}/"
        f"{len(stored.claims)}"
    )
    for claim_id, problems in broken[:20]:
        print(f"  {claim_id}: {'; '.join(problems)}")
    if broken or stale or len(by_id) != len(stored.claims):
        sys.exit(1)


def main() -> None:
    """Compiles mail, or checks what is stored."""
    parser = argparse.ArgumentParser(prog="compile_mail")
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run", help="Compile the chosen mails.")
    which = run.add_mutually_exclusive_group(required=True)
    which.add_argument("--sample", type=int, help="A spread of this many.")
    which.add_argument("--pilot", action="store_true")
    which.add_argument("--all", action="store_true")
    which.add_argument("--ids", help="Message ids, comma-separated.")
    which.add_argument("--plan", help="A snapshot plan file: its mails.")
    run.add_argument("--limit", type=int, help="Only the oldest N of them.")
    run.add_argument("--label", default="run", help="Names the report.")
    commands.add_parser("check", help="Recheck every stored claim.")
    arguments = parser.parse_args()
    if arguments.command == "check":
        _check()
    else:
        asyncio.run(_run(arguments))


if __name__ == "__main__":
    main()
