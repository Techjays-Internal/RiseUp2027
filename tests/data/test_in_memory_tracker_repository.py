import pytest

from standup_copilot.data.repositories.in_memory_tracker_repository import (
    InMemoryTrackerRepository,
)
from tests.contracts.tracker_repository_contract import (
    TrackerRepositoryContract,
    make_item,
)


class TestInMemoryTrackerRepository(TrackerRepositoryContract):
    @pytest.fixture
    def repo(self):
        return InMemoryTrackerRepository()

    def test_ids_increment_after_seed(self, repo):
        repo.seed([make_item(id=10)])
        assert repo.add(make_item()) == 11
        assert len(repo.all()) == 2
