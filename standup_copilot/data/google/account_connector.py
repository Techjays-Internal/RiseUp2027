"""Connect a Google account through the browser flow and store its token."""
from pathlib import Path
from typing import Callable

from google.oauth2.credentials import Credentials

from standup_copilot.data.google.file_account_store import FileAccountStore
from standup_copilot.data.google.legacy_migration import LegacyMigration
from standup_copilot.domain.entities.account import Account


class ConnectError(Exception):
    """Connecting an account failed; the message is safe to show to the user."""


class GoogleAccountConnector:
    def __init__(
        self,
        credentials_file: Path,
        store: FileAccountStore,
        migration: LegacyMigration,
        run_flow: Callable[[Path, str], Credentials],
        profile_email: Callable[[Credentials], str],
    ):
        self._credentials_file = Path(credentials_file)
        self._store = store
        self._migration = migration
        self._run_flow = run_flow
        self._profile_email = profile_email

    def connect(self, login_hint: str) -> Account:
        if not self._credentials_file.is_file():
            raise ConnectError(
                f"Google OAuth client file not found: {self._credentials_file} "
                "(see README › Connect your Gmail accounts)"
            )
        self._migration.run()  # idempotent; keeps a usable legacy token from being orphaned
        try:
            creds = self._run_flow(self._credentials_file, login_hint)
            email = self._profile_email(creds)
        except Exception as exc:
            raise ConnectError(f"Could not connect the Google account: {exc}") from exc
        account = self._store.put(email, creds.to_json())
        self._migration.after_connect(account.key)
        return account
