"""Checks what is stored against the mailbox file. Changes nothing.

    make ingest-check

Arm A can only show the writer mail that the search may rank, so the
stored mail and vectors must be the mailbox, no more and no less:

1. Every mail of `MAILBOX_PATH` is stored once, under `MAILBOX_NAME` and
   `ACCESS_SCOPE`, with the hash of its source. Nothing else is stored.
2. Every mail has one vector of `EMBED_MODEL`, 768 numbers long, made
   from the text that mail has now.
3. Each stored vector is the cached vector of the same mail.
4. A spread of mails is embedded again with the model. Each new vector
   must be closest to the stored vector of its own mail.

Prints one line per check, writes counts to `evals/ingest/`, and ends
with exit code 1 when a check fails. The report holds no mail text.
"""

import argparse
import asyncio
import datetime
import json
import math
import pathlib
import sys

from utility_driven_rag_agent import agent_cli
from utility_driven_rag_agent.gathering.application import ingestion
from utility_driven_rag_agent.gathering.domain import memory
from utility_driven_rag_agent.gathering.domain import sampling
from utility_driven_rag_agent.gathering.infrastructure import embedding_index
from utility_driven_rag_agent.gathering.infrastructure import jsonl_mailbox
from utility_driven_rag_agent.gathering.infrastructure import reference_search
from utility_driven_rag_agent.gathering.infrastructure.postgres import (
    connection,
)
from utility_driven_rag_agent.gathering.infrastructure.postgres import (
    mail_store,
)
from utility_driven_rag_agent.runtime import settings

_ROOT = pathlib.Path(__file__).resolve().parents[2]
_REPORTS = _ROOT / "evals" / "ingest"
DIMENSIONS = 768
# Stored vectors are 4-byte floats, as the cache is.
SAME = 1e-6
SEED = 20261218


def _numbers(text: str) -> list[float]:
    return [float(one) for one in text.strip("[]").split(",")]


def _cosine(one: list[float], other: list[float]) -> float:
    size = math.sqrt(math.sumprod(one, one) * math.sumprod(other, other))
    return math.sumprod(one, other) / size if size else 0.0


async def _run(sample: int) -> bool:
    config = settings.load()
    path = agent_cli.in_repo(config.mailbox_path)
    messages = jsonl_mailbox.JsonlMailbox(path).all_messages()
    by_id = {one.id: one for one in messages}
    model = config.embed_model
    try:
        database = connection.connect(config.database_url, read_only=True)
    except connection.DatabaseUnavailableError as error:
        sys.exit(str(error))
    checks: dict[str, dict[str, object]] = {}

    def check(name: str, wrong: int, **facts: object) -> None:
        checks[name] = {"passed": wrong == 0, "wrong": wrong} | facts
        told = ", ".join(f"{key} {value}" for key, value in facts.items())
        print(f"{'OK  ' if wrong == 0 else 'FAIL'}  {name}: {told}")

    with database:
        mails = database.execute(
            "SELECT message_id, mailbox, access_scope, source_hash "
            "FROM source_mail"
        ).fetchall()
        stored = {row["message_id"]: row for row in mails}
        wanted = (config.mailbox_name, config.access_scope)
        check(
            "1 the stored mail is the mailbox file",
            len(set(by_id) ^ set(stored))
            + sum(
                1
                for one, row in stored.items()
                if one in by_id
                and (
                    (row["mailbox"], row["access_scope"]) != wanted
                    or row["source_hash"] != memory.source_hash(by_id[one])
                )
            ),
            in_file=len(by_id),
            stored=len(mails),
            mailbox=config.mailbox_name,
            access_scope=config.access_scope,
            other_owner=sum(
                1
                for row in mails
                if (row["mailbox"], row["access_scope"]) != wanted
            ),
        )

        vectors = database.execute(
            "SELECT message_id, model, text_hash, "
            "vector_dims(embedding) AS size, embedding::text AS embedding "
            "FROM mail_vector"
        ).fetchall()
        own = {
            row["message_id"]: row for row in vectors if row["model"] == model
        }
        check(
            "2 every mail has one vector of its present text",
            len(set(by_id) ^ set(own))
            + sum(1 for row in vectors if row["model"] != model)
            + sum(
                1
                for one, row in own.items()
                if one in by_id
                and (
                    row["size"] != DIMENSIONS
                    or row["text_hash"]
                    != ingestion.text_hash(embedding_index.text_of(by_id[one]))
                )
            ),
            model=model,
            vectors=len(vectors),
            dimensions=sorted({row["size"] for row in vectors}),
        )

        cache = embedding_index.FileVectorCache(
            agent_cli.in_repo(config.index_dir)
        ).read(model)
        verdict = ingestion.cache_verdict(
            cache,
            model=model,
            mailbox_checksum=embedding_index.checksum_of(path),
        )
        cached = cache.vectors if cache is not None else {}
        furthest = 0.0
        differ = 0
        for one, row in own.items():
            theirs = cached.get(one)
            if theirs is None:
                differ += 1
                continue
            gap = max(
                abs(a - b)
                for a, b in zip(_numbers(row["embedding"]), theirs, strict=True)
            )
            furthest = max(furthest, gap)
            differ += gap > SAME
        check(
            "3 each stored vector is the cached vector of the same mail",
            differ + (verdict != "accepted"),
            cache=verdict,
            compared=len(own),
            largest_difference=f"{furthest:.2e}",
        )

        chosen = sampling.representative(messages, sample, seed=SEED)
        embedder = reference_search.build_embedder(
            model, config.ollama_base_url
        )
        fresh = await embedder.embed_documents(
            [embedding_index.text_of(one) for one in chosen]
        )
        elsewhere = 0
        lowest = 1.0
        for message, vector in zip(chosen, fresh, strict=True):
            nearest = database.execute(
                "SELECT message_id, text_hash FROM mail_vector "
                "WHERE model = %s "
                "ORDER BY embedding <=> %s::vector, message_id LIMIT 1",
                (model, mail_store.vector_text(vector)),
            ).fetchone()
            assert nearest is not None
            mine = own[message.id]
            lowest = min(lowest, _cosine(vector, _numbers(mine["embedding"])))
            # Two mails with the very same text have the very same vector.
            elsewhere += (
                nearest["message_id"] != message.id
                and nearest["text_hash"] != mine["text_hash"]
            )
        check(
            "4 a mail embedded again lands on its own stored vector",
            elsewhere + (lowest < 0.999),
            embedded_again=len(chosen),
            lowest_cosine_to_own=f"{lowest:.6f}",
            nearest_is_another_mail=elsewhere,
        )

    started = datetime.datetime.now(datetime.UTC)
    passed = all(one["passed"] for one in checks.values())
    _REPORTS.mkdir(parents=True, exist_ok=True)
    name = f"{started:%Y%m%dT%H%M%SZ}-check.json"
    summary = {
        "checked_at": f"{started:%Y-%m-%dT%H:%M:%SZ}",
        "database": connection.described(config.database_url),
        "mailbox_file_sha256": embedding_index.checksum_of(path),
        "checks": checks,
        "passed": passed,
    }
    (_REPORTS / name).write_text(json.dumps(summary, indent=2) + "\n", "utf-8")
    print(f"report  evals/ingest/{name}")
    return passed


def main() -> None:
    """Runs the checks."""
    parser = argparse.ArgumentParser(prog="ingest-check", description=__doc__)
    parser.add_argument(
        "--sample",
        type=int,
        default=40,
        help="How many mails to embed again with the model. Default: 40.",
    )
    arguments = parser.parse_args()
    sys.exit(0 if asyncio.run(_run(arguments.sample)) else 1)


if __name__ == "__main__":
    main()
