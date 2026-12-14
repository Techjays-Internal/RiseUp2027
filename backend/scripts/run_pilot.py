"""The 20-message extraction pilot of roadmap step 2.

    cd backend && uv run python scripts/run_pilot.py compile
    cd backend && uv run python scripts/run_pilot.py score <attempt folder>

`compile` runs the claim compiler from the settings over the mails of
`evals/pilot/reference.json`, oldest first, and writes a new attempt
folder under `evals/pilot/attempts/`. Each mail may link to the claims of
the pilot mails before it. It then scores the attempt.

`score` scores an attempt again. With a `supported.json` in the folder
(claim id to true or false, written by whoever read the claims) it also
counts supported claims, and a fact then counts as recovered only
through a claim judged supported. Without one that check stays open,
and the pilot is not passed.

An attempt of an earlier compiler version is kept as it was reviewed:
scoring it again with today's checks prints the result and writes
nothing into its folder.

Nothing here reads the expected facts before the model has answered: the
compiler sees one mail at a time and never the reference.
"""

import argparse
import asyncio
import datetime
import json
import pathlib
import sys
import time
from typing import Any

from utility_driven_rag_agent import agent_cli
from utility_driven_rag_agent.gathering.application import extraction
from utility_driven_rag_agent.gathering.domain import mail
from utility_driven_rag_agent.gathering.domain import memory
from utility_driven_rag_agent.gathering.domain import pilot
from utility_driven_rag_agent.gathering.infrastructure import jsonl_mailbox
from utility_driven_rag_agent.runtime import settings

_ROOT = pathlib.Path(__file__).resolve().parents[2]
_PILOT = _ROOT / "evals" / "pilot"
_REFERENCE = _PILOT / "reference.json"
_ATTEMPTS = _PILOT / "attempts"


def _reference() -> pilot.Reference:
    return pilot.Reference.model_validate_json(_REFERENCE.read_text("utf-8"))


def _messages(config: settings.Settings) -> dict[str, mail.Message]:
    mailbox = jsonl_mailbox.JsonlMailbox(agent_cli.in_repo(config.mailbox_path))
    return {message.id: message for message in mailbox.all_messages()}


async def _compile(config: settings.Settings, folder: pathlib.Path) -> None:
    reference = _reference()
    messages = _messages(config)
    problems = pilot.reference_problems(reference, messages)
    if problems:
        print("The reference set is not usable:", *problems, sep="\n  ")
        sys.exit(2)
    compiler = agent_cli.build_compiler(config)
    ordered = sorted(
        (messages[expected.id] for expected in reference.messages),
        key=lambda message: (message.sent_at, message.id),
    )
    claims: list[memory.Claim] = []
    aliases: list[memory.Alias] = []
    started = time.perf_counter()
    with (folder / "compiled.jsonl").open("w", encoding="utf-8") as out:
        for number, message in enumerate(ordered, start=1):
            compiled = await compiler.compile(message, claims, aliases)
            claims += compiled.claims
            aliases += compiled.aliases
            out.write(compiled.model_dump_json() + "\n")
            out.flush()
            seconds = sum(call.seconds for call in compiled.calls)
            state = "FAILED" if compiled.failed else "ok"
            print(
                f"{number:>2}/{len(ordered)}  {message.id}  {state:<6}  "
                f"{len(compiled.claims)} kept  "
                f"{len(compiled.rejected)} dropped  {seconds:5.1f} s",
                flush=True,
            )
    (folder / "run.json").write_text(
        json.dumps(
            {
                "started_at": folder.name,
                "model": config.llm_model,
                "fake_model": config.llm_model == "test",
                "compiler_version": extraction.COMPILER_VERSION,
                "reference_version": reference.version,
                "mailbox": config.mailbox_name,
                "access_scope": config.access_scope,
                "wall_seconds": round(time.perf_counter() - started, 2),
            },
            indent=2,
        )
        + "\n",
        "utf-8",
    )


def _load(folder: pathlib.Path) -> list[extraction.Compiled]:
    lines = (folder / "compiled.jsonl").read_text("utf-8").splitlines()
    return [
        extraction.Compiled.model_validate_json(line)
        for line in lines
        if line.strip()
    ]


def _score(config: settings.Settings, folder: pathlib.Path) -> pilot.Score:
    reference = _reference()
    messages = _messages(config)
    compiled = _load(folder)
    verdicts_path = folder / "supported.json"
    supported: dict[str, bool] | None = None
    if verdicts_path.is_file():
        raw: dict[str, Any] = json.loads(verdicts_path.read_text("utf-8"))
        supported = {
            claim_id: bool(verdict["supported"])
            for claim_id, verdict in raw["claims"].items()
        }
    version = (
        compiled[0].compiler_version
        if compiled
        else extraction.COMPILER_VERSION
    )
    found = pilot.score(
        reference,
        {one.message_id: one.claims for one in compiled},
        [alias for one in compiled for alias in one.aliases],
        messages,
        compiler_version=version,
        access_scopes=(config.access_scope,),
        failed_messages=[one.message_id for one in compiled if one.failed],
        supported=supported,
    )
    calls = [call for one in compiled for call in one.calls]
    rejected = [drop for one in compiled for drop in one.rejected]
    reasons = sorted({drop.reason.value for drop in rejected})
    summary = {
        "passed": found.passed(),
        "critical_recall": [found.critical_recovered, found.critical_total],
        "supported": [found.supported, found.judged],
        "references_valid": [found.references_valid, found.claims],
        "leaks": len(found.leaks),
        "all_facts_recovered": [found.facts_recovered, found.facts_total],
        "kinds_agree": [found.kinds_agree, found.facts_recovered],
        "claims_kept": found.claims,
        "claims_dropped": {
            reason: sum(1 for drop in rejected if drop.reason.value == reason)
            for reason in reasons
        },
        "links": sum(
            len(claim.supersedes) + len(claim.cancels)
            for one in compiled
            for claim in one.claims
        ),
        "aliases": sum(len(one.aliases) for one in compiled),
        "failed_messages": found.failed_messages,
        "truncated_messages": [
            one.message_id for one in compiled if one.truncated
        ],
        "model_requests": sum(call.requests for call in calls),
        "input_tokens": sum(call.input_tokens for call in calls),
        "output_tokens": sum(call.output_tokens for call in calls),
        "model_seconds": round(sum(call.seconds for call in calls), 2),
        "supported_judged_by": (
            json.loads(verdicts_path.read_text("utf-8")).get("judged_by")
            if verdicts_path.is_file()
            else None
        ),
        "owner_review_of_reference": reference.owner_review,
    }
    current = version == extraction.COMPILER_VERSION
    if current:
        (folder / "score.json").write_text(
            json.dumps(
                {"summary": summary, "score": found.model_dump(mode="json")},
                indent=2,
            )
            + "\n",
            "utf-8",
        )
    print()
    print(f"attempt            {folder.relative_to(_ROOT)}")
    print(
        f"compiler           {version}, "
        + (
            "written to score.json"
            if current
            else "an earlier attempt: scored with today's checks, "
            "nothing written"
        )
    )
    print(
        f"critical recall    {found.critical_recovered}/"
        f"{found.critical_total} = {found.critical_recall:.0%}  (need 80%)"
    )
    if found.supported_share is None:
        print("supported claims   not judged yet  (need 90%)")
    else:
        print(
            f"supported claims   {found.supported}/{found.judged} = "
            f"{found.supported_share:.0%}  (need 90%, all "
            f"{found.claims} judged)"
        )
    print(
        f"valid references   {found.references_valid}/{found.claims} = "
        f"{found.references_share:.0%}  (need 100%)"
    )
    print(f"leaks              {len(found.leaks)}  (need 0)")
    print(f"failed mails       {len(found.failed_messages)}  (need 0)")
    print(f"PILOT              {'PASS' if found.passed() else 'NOT PASSED'}")
    for fact in found.facts:
        if fact.critical and not fact.recovered:
            only = (
                f", matched only by unsupported "
                f"{', '.join(fact.unsupported_matches)}"
                if fact.unsupported_matches
                else ""
            )
            print(
                f"  missed critical fact {fact.fact_id} in "
                f"{fact.message_id}{only}"
            )
    for broken in found.invalid_claims:
        print(f"  invalid {broken.claim_id}: {'; '.join(broken.problems)}")
    for leak in found.leaks:
        print(f"  leak: {leak}")
    return found


def main() -> None:
    """Runs or scores one pilot attempt."""
    parser = argparse.ArgumentParser(prog="run_pilot")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("compile", help="Run the compiler, then score.")
    again = commands.add_parser("score", help="Score an attempt again.")
    again.add_argument("folder", type=pathlib.Path)
    arguments = parser.parse_args()

    config = settings.load()
    if arguments.command == "score":
        _score(config, arguments.folder.resolve())
        return
    if config.llm_model == "test":
        print("WARNING: LLM_MODEL is 'test', the FAKE model. No facts.")
    started = datetime.datetime.now(datetime.UTC)
    folder = _ATTEMPTS / f"{started:%Y%m%dT%H%M%SZ}"
    folder.mkdir(parents=True)
    asyncio.run(_compile(config, folder))
    _score(config, folder)


if __name__ == "__main__":
    main()
