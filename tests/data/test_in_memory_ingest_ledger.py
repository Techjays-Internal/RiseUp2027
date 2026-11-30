import pytest

from standup_copilot.data.repositories.in_memory_ingest_ledger import InMemoryIngestLedger
from tests.contracts.ingest_ledger_contract import IngestLedgerContract


class TestInMemoryIngestLedger(IngestLedgerContract):
    @pytest.fixture
    def ledger(self):
        return InMemoryIngestLedger()
