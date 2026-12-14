"""Measures what each share of the evidence tokens for memory delivers.

    make memory-share                    shares 0, 500, 1000, 1500, 2000
    make memory-share SNAPSHOT=dev-500-v7 SHARES="0 250 500"

Arm B shows its writer a memory slice and mail from one search. Both are
charged to one ceiling of 2,000 evidence tokens, so a token given to
memory is one the mail does not get. This script runs arm B on every
development case at several shares and counts what reached the writer.

No model is asked. The search, the slice, the packer and the ceilings
are code and run as they do in a real run. A stand-in answers for the
writer with an empty brief, so the counts are of what the writer was
shown, never of what it made of it.

What is counted, over the things the cases need:

- reached the writer either way,
- its sentence stood in mail text that was shown,
- a memory claim cited at its sentence was shown.

The share is chosen by a rule fixed before the numbers were seen:

1. most needed things reached the writer,
2. then most of them as mail text (the words of the mail itself),
3. then the smaller share.

Every share is reported, not only the chosen one. The choice is made on
the development cases and is not tuned further: it is one number, kept
in `pipeline.MEMORY_TOKENS`.

Needs the database (`make db`) and the embedding model.
"""

import argparse
import asyncio
from collections.abc import Sequence
import datetime
import json
import os
import pathlib
import sys
from typing import Any

from utility_driven_rag_agent import agent_cli
from utility_driven_rag_agent.gathering.application import gathering_service
from utility_driven_rag_agent.gathering.application import pipeline
from utility_driven_rag_agent.gathering.domain import arms
from utility_driven_rag_agent.gathering.domain import aspects
from utility_driven_rag_agent.gathering.domain import briefs
from utility_driven_rag_agent.gathering.domain import budgets
from utility_driven_rag_agent.gathering.domain import grading
from utility_driven_rag_agent.gathering.domain import mail
from utility_driven_rag_agent.gathering.domain import traces
from utility_driven_rag_agent.gathering.infrastructure import jsonl_mailbox
from utility_driven_rag_agent.gathering.infrastructure import pipeline_adapters
from utility_driven_rag_agent.gathering.infrastructure.postgres import (
    connection,
)
from utility_driven_rag_agent.runtime import settings

_ROOT = pathlib.Path(__file__).resolve().parents[2]
_OUT = _ROOT / "evals" / "memory_share"
SHARES = (0, 500, 1000, 1500, 2000)
SNAPSHOT = "dev-500-v7"


class Silent:
    """Composes as the real writer does. Answers with an empty brief."""

    def __init__(self, real: pipeline_adapters.PydanticAIEvidenceWriter):
        """Initializes the stand-in with the real composer."""
        self._real = real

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
        """Returns a brief that says nothing. No model is asked."""
        return pipeline.Written(
            brief=briefs.Brief(
                situation="", evidence=[], conflicts=[], gaps=[], uncertain=[]
            ),
            step=traces.TraceStep(
                kind=traces.StepKind.MODEL,
                name=pipeline.WRITER,
                latency_seconds=0.0,
                note="share sweep: an empty brief, no model call",
            ),
        )


class NoFiles:
    """Keeps no trace file: a sweep run is a measure, not a run of record."""

    def write(self, trace: traces.Trace) -> str:
        """Writes nothing and names no file."""
        return ""


def _need(need: aspects.Need) -> dict[str, Any]:
    return {
        "role": need.role.value,
        "message_ids": list(need.message_ids),
        "reach": need.reach.value,
        "sentence_in_mail_shown": need.via_mail,
        "memory": need.memory.value if need.memory is not None else None,
    }


async def _at(
    config: settings.Settings,
    label: str,
    share: int,
    cases: Sequence[grading.Case],
    stored: dict[str, mail.Message],
) -> dict[str, Any]:
    """Runs every case at one share and counts what reached the writer."""
    ceilings = budgets.Ceilings()
    service = gathering_service.GatheringService(
        jsonl_mailbox.JsonlMailbox(agent_cli.in_repo(config.mailbox_path)),
        agent_cli.build_arm(
            config,
            arms.Arm.B,
            writer=Silent(
                pipeline_adapters.PydanticAIEvidenceWriter(
                    None, owner=config.mailbox_owner
                )
            ),
            snapshot=label,
            memory_tokens=share,
        ),
        NoFiles(),
        max_steps=ceilings.model_requests,
        time_limit_seconds=ceilings.elapsed_seconds,
    )
    rows: list[dict[str, Any]] = []
    reports: list[aspects.Report] = []
    for case in cases:
        result = await service.run(
            case.trigger_id, goal=case.goal, as_of=case.as_of
        )
        record = result.trace.pipeline
        assert record is not None
        report = aspects.grade(case, result.trace, stored)
        assert report is not None
        reports.append(report)
        read = record.memory
        rows.append(
            {
                "case_id": case.case_id,
                "writer_called": record.writer_input is not None,
                "memory_claims": len(arms.delivered_memory(record)),
                "memory_tokens": read.tokens if read is not None else 0,
                "mails_shown": len(arms.delivered(record)),
                "mail_tokens": sum(
                    one.tokens for one in arms.delivered(record)
                ),
                "evidence_tokens": record.usage.evidence_tokens,
                "needs": [_need(need) for need in report.needs],
            }
        )
    needs = aspects.tally(reports)["needs"]
    return {
        "share": share,
        "needs": needs["needs"],
        "reached_the_writer": needs["reached_the_writer"],
        "sentence_in_mail_shown": needs["sentence_in_mail_shown"],
        "sentence_in_memory_shown": needs["sentence_in_memory_shown"],
        "writer_not_called": sum(1 for row in rows if not row["writer_called"]),
        "memory_tokens": sum(row["memory_tokens"] for row in rows),
        "mail_tokens": sum(row["mail_tokens"] for row in rows),
        "most_evidence_tokens_in_a_run": max(
            row["evidence_tokens"] for row in rows
        ),
        "cases": rows,
    }


def chosen(rows: Sequence[dict[str, Any]]) -> int:
    """The share the rule picks. See the top of this file."""
    best = max(
        rows,
        key=lambda row: (
            row["reached_the_writer"],
            row["sentence_in_mail_shown"],
            -row["share"],
        ),
    )
    return int(best["share"])


def main() -> None:
    """Sweeps the shares and prints one line for each."""
    parser = argparse.ArgumentParser(prog="memory-share", description=__doc__)
    parser.add_argument("--snapshot", default=SNAPSHOT)
    parser.add_argument("--shares", type=int, nargs="+", default=list(SHARES))
    arguments = parser.parse_args()
    os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")
    config = settings.load()
    cases = agent_cli.load_cases(config)
    stored = agent_cli.stored_mail(config)
    started = datetime.datetime.now(datetime.UTC)

    print(f"snapshot  {arguments.snapshot}, {len(cases)} cases, no model")
    print(f"database  {connection.described(config.database_url)}")
    rows: list[dict[str, Any]] = []
    for share in arguments.shares:
        try:
            row = asyncio.run(
                _at(config, arguments.snapshot, share, cases, stored)
            )
        except connection.DatabaseUnavailableError as problem:
            sys.exit(f"NO DATABASE: {problem}")
        except agent_cli.SnapshotError as problem:
            sys.exit(f"NO SNAPSHOT: {problem}")
        rows.append(row)
        print(
            f"share {share:>4}  reached {row['reached_the_writer']:>2} of "
            f"{row['needs']}  in mail text {row['sentence_in_mail_shown']:>2}"
            f"  in a memory claim {row['sentence_in_memory_shown']:>2}  "
            f"tokens: memory {row['memory_tokens']:>5}, mail "
            f"{row['mail_tokens']:>5}  writer not called "
            f"{row['writer_not_called']}"
        )
    pick = chosen(rows)
    print(f"chosen    {pick} (most reached, then most as mail text, then less)")

    _OUT.mkdir(parents=True, exist_ok=True)
    out = _OUT / f"{arguments.snapshot}-{started:%Y%m%dT%H%M%SZ}.json"
    out.write_text(
        json.dumps(
            {
                "snapshot": arguments.snapshot,
                "started_at": f"{started:%Y-%m-%dT%H:%M:%SZ}",
                "database": connection.described(config.database_url),
                "embed_model": config.embed_model,
                "model": None,
                "rule": [
                    "most needed things reached the writer",
                    "then most of them as mail text",
                    "then the smaller share",
                ],
                "chosen_share": pick,
                "in_the_code": pipeline.MEMORY_TOKENS,
                "shares": rows,
            },
            indent=2,
        )
        + "\n",
        "utf-8",
    )
    print(f"report    {out.relative_to(_ROOT)}")


if __name__ == "__main__":
    main()
