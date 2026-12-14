"""Shared contract: every ProjectStore implementation must pass this (LSP)."""
import pytest

from standup_copilot.domain.entities.project import ProjectAssignment
from standup_copilot.domain.repositories.project_store import ProjectStore


class ProjectStoreContract:
    @pytest.fixture
    def store(self) -> ProjectStore:
        raise NotImplementedError("subclasses must provide a store fixture")

    def test_empty_at_first(self, store):
        assert store.load() == {}

    def test_save_then_load_round_trips(self, store):
        saved = {"acme-standup": ProjectAssignment(series="acme-standup", project="Acme",
                                                   confirmed=True),
                 "one-on-one": ProjectAssignment(series="one-on-one", project=None,
                                                 reason="a 1:1")}
        store.save(saved)
        assert store.load() == saved

    def test_save_replaces_everything(self, store):
        store.save({"a": ProjectAssignment(series="a", project="A")})
        store.save({"b": ProjectAssignment(series="b", project="B")})
        assert list(store.load()) == ["b"]

    def test_loaded_dict_is_a_copy(self, store):
        store.save({"a": ProjectAssignment(series="a", project="A")})
        store.load().clear()
        assert list(store.load()) == ["a"]
