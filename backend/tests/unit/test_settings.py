import os
import pathlib

import pytest

from utility_driven_rag_agent.runtime import settings


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    # Registering the names here makes monkeypatch restore them afterwards,
    # even when settings.load() is what changed them.
    monkeypatch.delenv("TEMPORAL_ADDRESS", raising=False)
    monkeypatch.delenv("SOME_PROVIDER_API_KEY", raising=False)
    monkeypatch.delenv("OLLAMA_BASE_URL", raising=False)


def _write_dotenv(folder: pathlib.Path) -> None:
    (folder / ".env").write_text(
        "TEMPORAL_ADDRESS=from-dotenv:7233\nSOME_PROVIDER_API_KEY=secret\n"
    )


def test_load_falls_back_to_defaults_without_a_dotenv_file(
    tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.chdir(tmp_path)

    config = settings.load()

    assert config.temporal_address == "localhost:7233"


def test_load_reads_the_dotenv_file_of_a_parent_folder(
    tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch
):
    _write_dotenv(tmp_path)
    backend = tmp_path / "backend"
    backend.mkdir()
    monkeypatch.chdir(backend)

    config = settings.load()

    assert config.temporal_address == "from-dotenv:7233"


def test_load_exports_dotenv_values_so_provider_sdks_can_read_them(
    tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch
):
    _write_dotenv(tmp_path)
    monkeypatch.chdir(tmp_path)

    settings.load()

    assert os.environ["SOME_PROVIDER_API_KEY"] == "secret"


def test_a_real_environment_variable_wins_over_the_dotenv_file(
    tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch
):
    _write_dotenv(tmp_path)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("TEMPORAL_ADDRESS", "from-environment:7233")

    config = settings.load()

    assert config.temporal_address == "from-environment:7233"


def test_load_exports_a_default_ollama_address_for_pydantic_ai(
    tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch
):
    # Pydantic AI reads OLLAMA_BASE_URL from the environment and refuses
    # "ollama:" models without it.
    monkeypatch.chdir(tmp_path)

    settings.load()

    assert os.environ["OLLAMA_BASE_URL"] == "http://localhost:11434/v1"


def test_load_keeps_an_ollama_address_that_is_already_set(
    tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("OLLAMA_BASE_URL", "http://elsewhere:11434/v1")

    settings.load()

    assert os.environ["OLLAMA_BASE_URL"] == "http://elsewhere:11434/v1"
