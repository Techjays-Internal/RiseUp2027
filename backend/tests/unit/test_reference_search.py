"""Where plain search puts a message. No network: the fake embedder."""

import json
import pathlib
from typing import Any

import pytest

from utility_driven_rag_agent.gathering.application import gathering_service
from utility_driven_rag_agent.gathering.infrastructure import embedding_index
from utility_driven_rag_agent.gathering.infrastructure import jsonl_mailbox
from utility_driven_rag_agent.gathering.infrastructure import reference_search

AS_OF = "2002-06-01T00:00:00Z"
MODEL = "test"


def _raw(message_id: str, sent_at: str, body: str) -> dict[str, Any]:
    return {
        "id": message_id,
        "thread_id": f"t-{message_id}",
        "sent_at": sent_at,
        "from": "lead@example.com",
        "to": ["owner@example.com"],
        "cc": [],
        "subject": "Note",
        "body": body,
        "quoted": "",
        "folders": ["inbox"],
        "source_path": "x",
    }


MESSAGES = [
    _raw("m-rates", "2002-01-05T10:00:00Z", "Pipeline rates changed."),
    _raw("m-lunch", "2002-02-01T10:00:00Z", "Lunch on Friday with Robin?"),
    _raw("m-contact", "2002-03-01T10:00:00Z", "Use my name as the contact."),
    _raw("m-trigger", "2002-05-01T10:00:00Z", "Pipeline rates release."),
    _raw("m-late", "2002-07-01T10:00:00Z", "Pipeline rates later."),
]


@pytest.fixture
def path(tmp_path: pathlib.Path) -> pathlib.Path:
    file = tmp_path / "messages.jsonl"
    file.write_text("\n".join(json.dumps(m) for m in MESSAGES) + "\n")
    return file


async def _search(
    path: pathlib.Path, *, indexed: bool
) -> reference_search.ReferenceSearch:
    mailbox = jsonl_mailbox.JsonlMailbox(path)
    embedder = embedding_index.HashingEmbedder()
    index = None
    if indexed:
        messages = mailbox.all_messages()
        folder = path.parent / "index"
        embedding_index.save(
            folder,
            model=MODEL,
            checksum=embedding_index.checksum_of(path),
            ids=[message.id for message in messages],
            vectors=await embedder.embed_documents(
                [embedding_index.text_of(message) for message in messages]
            ),
        )
        index = embedding_index.load(
            folder, model=MODEL, checksum=embedding_index.checksum_of(path)
        )
    return reference_search.ReferenceSearch(
        mailbox, embedder=embedder, index=index
    )


def _request(
    path: pathlib.Path,
    trigger: str,
    *,
    goal: str | None = None,
    as_of: str | None = AS_OF,
) -> gathering_service.RunRequest:
    return gathering_service.RunRequest(
        trigger=trigger,
        trigger_message=jsonl_mailbox.JsonlMailbox(path).find(trigger),
        goal=goal,
        as_of=as_of,
        max_steps=8,
        time_limit_seconds=30.0,
    )


async def test_a_message_sharing_the_trigger_words_ranks_first_by_text(
    path: pathlib.Path,
):
    search = await _search(path, indexed=True)

    [rank] = await search.ranks(_request(path, "pipeline rates"), ["m-rates"])

    assert rank.text_rank == 1
    assert rank.semantic_rank == 1
    assert rank.search_would_miss is False


async def test_a_message_sharing_no_word_has_no_text_rank(path: pathlib.Path):
    search = await _search(path, indexed=True)

    [rank] = await search.ranks(_request(path, "pipeline rates"), ["m-lunch"])

    assert rank.text_rank is None
    assert rank.semantic_rank is not None


async def test_the_goal_counts_when_it_ranks_a_message_better(
    path: pathlib.Path,
):
    search = await _search(path, indexed=True)
    request = _request(path, "pipeline rates", goal="Who is the contact name?")

    [rank] = await search.ranks(request, ["m-contact"])

    assert rank.text_rank == 1


async def test_mail_dated_as_of_or_later_gets_no_rank(path: pathlib.Path):
    search = await _search(path, indexed=True)

    [rank] = await search.ranks(_request(path, "pipeline rates"), ["m-late"])

    assert rank.text_rank is None
    assert rank.semantic_rank is None


async def test_the_trigger_itself_is_never_ranked(path: pathlib.Path):
    search = await _search(path, indexed=True)
    request = _request(path, "m-trigger", as_of=None)

    ranks = await search.ranks(request, ["m-trigger", "m-rates"])

    assert ranks[0].text_rank is None
    assert ranks[0].semantic_rank is None
    assert ranks[1].text_rank is not None


async def test_without_an_index_nothing_is_said_about_semantic_search(
    path: pathlib.Path,
):
    search = await _search(path, indexed=False)

    [rank] = await search.ranks(_request(path, "pipeline rates"), ["m-lunch"])

    assert search.semantic is False
    assert rank.semantic is False
    assert rank.semantic_rank is None
    assert rank.search_would_miss is None


def test_an_unknown_embedding_model_is_refused():
    with pytest.raises(ValueError, match="EMBED_MODEL"):
        reference_search.build_embedder("openai:text-embedding-3-small", "")
