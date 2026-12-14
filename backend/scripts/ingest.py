"""Imports the mailbox and its vectors into the database.

    make ingest

Reads `MAILBOX_PATH`, stores every mail under `MAILBOX_NAME` and
`ACCESS_SCOPE`, and stores one vector per mail for `EMBED_MODEL`.
Vectors are taken from the cache `make index` wrote when that cache
matches this mailbox file. Any other vector is made with the model.

Safe to stop and to run again: what is stored is skipped. Each run
writes a report to `evals/ingest/`. The report holds counts only.
"""

import asyncio
import datetime
import json
import pathlib
import sys
import time

from utility_driven_rag_agent import agent_cli
from utility_driven_rag_agent.gathering.application import ingestion
from utility_driven_rag_agent.gathering.infrastructure import embedding_index
from utility_driven_rag_agent.gathering.infrastructure import jsonl_mailbox
from utility_driven_rag_agent.gathering.infrastructure import reference_search
from utility_driven_rag_agent.gathering.infrastructure.postgres import (
    connection,
)
from utility_driven_rag_agent.gathering.infrastructure.postgres import (
    mail_store,
)
from utility_driven_rag_agent.gathering.infrastructure.postgres import (
    migrations,
)
from utility_driven_rag_agent.runtime import settings

_ROOT = pathlib.Path(__file__).resolve().parents[2]
_REPORTS = _ROOT / "evals" / "ingest"


async def _run() -> None:
    config = settings.load()
    path = agent_cli.in_repo(config.mailbox_path)
    messages = jsonl_mailbox.JsonlMailbox(path).all_messages()
    checksum = embedding_index.checksum_of(path)
    try:
        database = connection.connect(config.database_url)
    except connection.DatabaseUnavailableError as error:
        sys.exit(str(error))
    started = datetime.datetime.now(datetime.UTC)
    clock = time.perf_counter()
    with database:
        applied = migrations.apply(database)
        database.commit()
        for name in applied:
            print(f"applied migration {name}")
        try:
            report = await ingestion.ingest(
                messages,
                mailbox=config.mailbox_name,
                access_scope=config.access_scope,
                model=config.embed_model,
                mailbox_checksum=checksum,
                text_chars=embedding_index.TEXT_CHARS,
                sink=mail_store.PostgresMailSink(database),
                cache=embedding_index.FileVectorCache(
                    agent_cli.in_repo(config.index_dir)
                ),
                embedder=reference_search.build_embedder(
                    config.embed_model, config.ollama_base_url
                ),
            )
        except (
            ingestion.ConflictingMailError,
            ingestion.WrongDimensionsError,
        ) as error:
            sys.exit(str(error))
    seconds = round(time.perf_counter() - clock, 2)
    summary = {
        "started_at": f"{started:%Y-%m-%dT%H:%M:%SZ}",
        "seconds": seconds,
        "mailbox_file_sha256": checksum,
        "migrations_applied_now": applied,
        "report": report.model_dump(mode="json"),
    }
    _REPORTS.mkdir(parents=True, exist_ok=True)
    name = f"{started:%Y%m%dT%H%M%SZ}.json"
    (_REPORTS / name).write_text(json.dumps(summary, indent=2) + "\n", "utf-8")
    print(f"mailbox            {report.mailbox}, {report.messages} mails")
    print(
        f"mail               {report.mail_added} added, "
        f"{report.mail_already_stored} already stored"
    )
    print(f"vector cache       {report.cache}")
    print(
        f"vectors            {report.vectors_from_cache} from the cache, "
        f"{report.vectors_embedded} embedded now, "
        f"{report.vectors_already_stored} already stored, "
        f"{report.vectors_stale} replaced as stale"
    )
    print(
        f"stored             {report.mail_stored} mails, "
        f"{report.vectors_stored} vectors of {report.model}"
    )
    print(f"time               {seconds} s")
    print(f"report             evals/ingest/{name}")
    if (
        report.mail_stored != report.messages
        or report.vectors_stored != report.messages
    ):
        sys.exit("INCOMPLETE: not every mail has its row and its vector.")


def main() -> None:
    """Runs the import."""
    asyncio.run(_run())


if __name__ == "__main__":
    main()
