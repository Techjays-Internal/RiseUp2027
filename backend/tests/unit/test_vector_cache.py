import pathlib

from utility_driven_rag_agent.gathering.application import ingestion
from utility_driven_rag_agent.gathering.infrastructure import embedding_index

MODEL = "ollama:embeddinggemma"


def _save(folder: pathlib.Path) -> None:
    embedding_index.save(
        folder,
        model=MODEL,
        checksum="abc",
        ids=["m-1", "m-2"],
        vectors=[[3.0, 4.0], [0.0, 2.0]],
    )


def test_the_cache_reports_what_the_files_hold(tmp_path: pathlib.Path):
    _save(tmp_path)

    found = embedding_index.FileVectorCache(tmp_path).read(MODEL)

    assert found is not None
    assert (found.model, found.mailbox_checksum) == (MODEL, "abc")
    assert (found.dimensions, found.whole) == (2, True)
    assert found.vectors["m-1"] == (0.6000000238418579, 0.800000011920929)
    assert found.vectors["m-2"] == (0.0, 1.0)


def test_no_files_is_no_cache(tmp_path: pathlib.Path):
    assert embedding_index.FileVectorCache(tmp_path).read(MODEL) is None


def test_a_vector_file_of_the_wrong_size_is_not_whole(tmp_path: pathlib.Path):
    _save(tmp_path)
    stored = tmp_path / "ollama-embeddinggemma.f32"
    stored.write_bytes(stored.read_bytes()[:-3])

    found = embedding_index.FileVectorCache(tmp_path).read(MODEL)

    assert found is not None
    assert not found.whole
    assert found.vectors == {}
    assert "not the size" in ingestion.cache_verdict(
        found.model_copy(update={"dimensions": ingestion.DIMENSIONS}),
        model=MODEL,
        mailbox_checksum="abc",
    )


def test_an_id_listed_twice_is_reported_and_neither_vector_is_handed_on(
    tmp_path: pathlib.Path,
):
    embedding_index.save(
        tmp_path,
        model=MODEL,
        checksum="abc",
        ids=["m-1", "m-2", "m-1", "m-3", "m-3", "m-3"],
        vectors=[
            [1.0, 0.0],
            [0.0, 1.0],
            [3.0, 4.0],
            [1.0, 0.0],
            [0.0, 1.0],
            [3.0, 4.0],
        ],
    )

    found = embedding_index.FileVectorCache(tmp_path).read(MODEL)

    assert found is not None
    assert found.whole
    assert found.repeated_ids == ("m-1", "m-3")
    assert found.vectors == {"m-2": (0.0, 1.0)}
    assert ingestion.cache_verdict(
        found.model_copy(update={"dimensions": ingestion.DIMENSIONS}),
        model=MODEL,
        mailbox_checksum="abc",
    ) == ("rejected: 2 message ids are listed more than once, first m-1")
