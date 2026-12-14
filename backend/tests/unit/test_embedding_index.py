import pathlib

import pytest

from utility_driven_rag_agent.gathering.infrastructure import embedding_index


def _save(folder: pathlib.Path, checksum: str = "abc") -> None:
    embedding_index.save(
        folder,
        model="fake",
        checksum=checksum,
        ids=["m-a", "m-b", "m-c"],
        vectors=[[1.0, 0.0], [0.0, 2.0], [3.0, 3.0]],
    )


def test_a_saved_index_loads_with_its_ids_and_model(tmp_path: pathlib.Path):
    _save(tmp_path)

    index = embedding_index.load(tmp_path, model="fake", checksum="abc")

    assert index is not None
    assert index.ids == ["m-a", "m-b", "m-c"]
    assert index.model == "fake"


def test_scores_are_cosines_so_length_does_not_matter(tmp_path: pathlib.Path):
    _save(tmp_path)
    index = embedding_index.load(tmp_path, model="fake", checksum="abc")
    assert index is not None

    scores = index.scores([0.0, 5.0], ["m-a", "m-b", "m-c"])

    assert scores["m-a"] == pytest.approx(0.0)
    assert scores["m-b"] == pytest.approx(1.0)
    assert scores["m-c"] == pytest.approx(0.7071, abs=1e-3)


def test_scores_cover_only_the_ids_asked_for(tmp_path: pathlib.Path):
    _save(tmp_path)
    index = embedding_index.load(tmp_path, model="fake", checksum="abc")
    assert index is not None

    assert set(index.scores([1.0, 0.0], ["m-b", "m-missing"])) == {"m-b"}


def test_no_index_file_means_no_index(tmp_path: pathlib.Path):
    assert embedding_index.load(tmp_path, model="fake", checksum="abc") is None


def test_an_index_built_from_another_mailbox_is_not_used(
    tmp_path: pathlib.Path,
):
    _save(tmp_path, checksum="old")

    assert embedding_index.load(tmp_path, model="fake", checksum="new") is None


def test_the_file_name_keeps_models_apart(tmp_path: pathlib.Path):
    _save(tmp_path)

    assert (
        embedding_index.load(tmp_path, model="other:model", checksum="abc")
        is None
    )


async def test_the_fake_embedder_puts_similar_text_closer():
    fake = embedding_index.HashingEmbedder()

    [rates, lunch] = await fake.embed_documents(
        ["pipeline rates fixed until december", "lunch on friday"]
    )
    query = await fake.embed_query("are the pipeline rates fixed")

    def cosine(a: list[float], b: list[float]) -> float:
        return sum(x * y for x, y in zip(a, b, strict=True))

    assert cosine(query, rates) > cosine(query, lunch)


async def test_the_fake_embedder_gives_the_same_vector_every_time():
    fake = embedding_index.HashingEmbedder()

    assert await fake.embed_query("rates") == await fake.embed_query("rates")
