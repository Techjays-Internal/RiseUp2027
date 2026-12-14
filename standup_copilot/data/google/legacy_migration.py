"""Moves the single legacy Google token and bare ledger ids to the per-account layout."""
from pathlib import Path
from typing import Callable

from google.oauth2.credentials import Credentials

from standup_copilot.data.google.credentials import GoogleAuthError, load_google_credentials
from standup_copilot.data.google.file_account_store import FileAccountStore
from standup_copilot.domain.repositories.ingest_ledger import IngestLedger


class LegacyMigration:
    def __init__(
        self,
        legacy_token: Path,
        credentials_file: Path,
        store: FileAccountStore,
        ledger: IngestLedger,
        profile_email: Callable[[Credentials], str],
        load_credentials: Callable[[Path], Credentials] | None = None,
    ):
        self._legacy = Path(legacy_token)
        self._store = store
        self._ledger = ledger
        self._profile_email = profile_email
        self._load = load_credentials or (
            lambda p: load_google_credentials(credentials_file, p, interactive=False)
        )

    def run(self) -> None:
        if not self._legacy.is_file() or self._store.list():
            return
        try:
            creds = self._load(self._legacy)
            email = self._profile_email(creds)
        except Exception:  # expired/revoked token or Gmail unreachable: retry next time
            return
        account = self._store.put(email, creds.to_json())
        self._ledger.prefix_bare_ids(f"{account.key}:")
        self._retire_legacy()

    def after_connect(self, key: str) -> None:
        if self._ledger.prefix_bare_ids(f"{key}:") > 0:
            self._retire_legacy()

    def _retire_legacy(self) -> None:
        if not self._legacy.is_file():
            return
        try:
            self._legacy.rename(self._legacy.with_name(self._legacy.name + ".migrated"))
        except FileNotFoundError:
            pass  # another process (CLI vs web) retired it between check and rename
