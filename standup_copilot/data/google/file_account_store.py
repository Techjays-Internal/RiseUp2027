"""File-backed AccountStore: one OAuth token file per account plus a JSON index."""
import json
from datetime import datetime
from pathlib import Path
from typing import Callable

from standup_copilot.data.google.credentials import write_private_file
from standup_copilot.domain.entities.account import Account
from standup_copilot.domain.repositories.account_store import AccountStore
from standup_copilot.domain.rules.accounts import account_key

_INDEX = "accounts.json"


def _no_revoke(token_json: str) -> None:
    return None


class FileAccountStore(AccountStore):
    def __init__(self, directory: Path, revoke: Callable[[str], None] = _no_revoke):
        self._dir = Path(directory)
        self._revoke = revoke

    def token_path(self, key: str) -> Path:
        return self._dir / f"{key}.json"

    def put(self, email: str, token_json: str) -> Account:
        key = account_key(email)
        write_private_file(self.token_path(key), token_json)
        index = self._read()
        prev = index.get(key)
        account = Account(
            key=key,
            email=email.strip(),
            status="ok",
            last_error="",
            last_fetched=prev.last_fetched if prev else None,
        )
        index[key] = account
        self._write(index)
        return account

    def list(self) -> list[Account]:
        return sorted(self._read().values(), key=lambda a: a.email)

    def get(self, key: str) -> Account | None:
        return self._read().get(key)

    def mark_ok(self, key: str, fetched_at: datetime) -> None:
        self._update(key, status="ok", last_error="", last_fetched=fetched_at)

    def mark_needs_sign_in(self, key: str, error: str) -> None:
        self._update(key, status="needs_sign_in", last_error=error)

    def mark_error(self, key: str, error: str) -> None:
        self._update(key, last_error=error)

    def remove(self, key: str) -> None:
        index = self._read()
        if key not in index:
            return
        path = self.token_path(key)
        try:
            token_json = path.read_text()
        except OSError:
            token_json = None
        if token_json is not None:
            try:
                self._revoke(token_json)
            except Exception:
                pass
        path.unlink(missing_ok=True)
        del index[key]
        self._write(index)

    def _update(self, key: str, **changes) -> None:
        index = self._read()
        if key not in index:
            return
        index[key] = index[key].model_copy(update=changes)
        self._write(index)

    def _read(self) -> dict[str, Account]:
        try:
            raw = json.loads((self._dir / _INDEX).read_text())
            if not isinstance(raw, dict):
                return {}
            out = {}
            for key, row in raw.items():
                fetched = row.get("last_fetched")
                out[key] = Account(
                    key=key,
                    email=row["email"],
                    status=row.get("status", "ok"),
                    last_error=row.get("last_error", ""),
                    last_fetched=datetime.fromisoformat(fetched) if fetched else None,
                )
            return out
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            return {}

    def _write(self, index: dict[str, Account]) -> None:
        raw = {
            key: {
                "email": a.email,
                "status": a.status,
                "last_error": a.last_error,
                "last_fetched": a.last_fetched.isoformat() if a.last_fetched else None,
            }
            for key, a in index.items()
        }
        write_private_file(self._dir / _INDEX, json.dumps(raw, indent=2))
