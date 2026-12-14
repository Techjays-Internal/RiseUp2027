"""Embeds the mailbox once, for the semantic ranking the page shows.

    make index

Reads `EMBED_MODEL` (default "test", a fake with no network; a real one is
`ollama:embeddinggemma`) and writes two files to `INDEX_DIR`, named after
the model. The index records the checksum of the mailbox file, and is not
used if that file changes. No agent reads it: it is only the yardstick the
agents' finds are held against.
"""

import asyncio
import sys
import time

from utility_driven_rag_agent import agent_cli
from utility_driven_rag_agent.gathering.infrastructure import embedding_index
from utility_driven_rag_agent.gathering.infrastructure import jsonl_mailbox
from utility_driven_rag_agent.gathering.infrastructure import reference_search
from utility_driven_rag_agent.runtime import settings

_CHUNK = 256


async def _build() -> int:
    config = settings.load()
    path = agent_cli.in_repo(config.mailbox_path)
    messages = jsonl_mailbox.JsonlMailbox(path).all_messages()
    embedder = reference_search.build_embedder(
        config.embed_model, config.ollama_base_url
    )
    print(f"model    {config.embed_model}")
    print(f"mailbox  {path} ({len(messages)} messages)")
    started = time.perf_counter()
    vectors: list[list[float]] = []
    for start in range(0, len(messages), _CHUNK):
        chunk = messages[start : start + _CHUNK]
        vectors += await embedder.embed_documents(
            [embedding_index.text_of(message) for message in chunk]
        )
        spent = time.perf_counter() - started
        print(f"  {len(vectors):>5} of {len(messages)}  {spent:6.1f} s")
    written = embedding_index.save(
        agent_cli.in_repo(config.index_dir),
        model=config.embed_model,
        checksum=embedding_index.checksum_of(path),
        ids=[message.id for message in messages],
        vectors=vectors,
    )
    print(f"written  {written}")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(_build()))
