import pytest

from standup_copilot.data.repositories.in_memory_project_store import InMemoryProjectStore
from standup_copilot.data.repositories.json_project_store import JsonProjectStore
from tests.contracts.project_store_contract import ProjectStoreContract


class TestInMemoryProjectStore(ProjectStoreContract):
    @pytest.fixture
    def store(self):
        return InMemoryProjectStore()


class TestJsonProjectStore(ProjectStoreContract):
    @pytest.fixture
    def store(self, tmp_path):
        return JsonProjectStore(tmp_path / "sub" / "projects.json")


def test_broken_file_raises_instead_of_forgetting_choices(tmp_path):
    path = tmp_path / "projects.json"
    path.write_text("{not json")
    with pytest.raises(ValueError, match="unreadable project list"):
        JsonProjectStore(path).load()
