"""TranscriptSource composing one per-account source per connected Gmail account."""
from collections.abc import Callable
from datetime import date, datetime, timedelta

from standup_copilot.data.google.credentials import GoogleAuthError
from standup_copilot.domain.entities.account import Account
from standup_copilot.domain.entities.meeting_transcript import FetchProblem, FetchResult
from standup_copilot.domain.repositories.account_store import AccountStore
from standup_copilot.domain.repositories.transcript_source import TranscriptSource
from standup_copilot.domain.rules.accounts import join_source_id, split_source_id

DEFAULT_BACKFILL = timedelta(days=7)
NO_ACCOUNT_MESSAGE = "No Gmail account connected; connect one in the web page"
EXPIRED_REASON = "account sign-in expired"


class MultiAccountTranscriptSource(TranscriptSource):
    """Prefixes ids with the account key and isolates per-account failures."""

    def __init__(
        self,
        store: AccountStore,
        make_source: Callable[[Account], TranscriptSource],
        has_history: Callable[[str], bool],
        today: Callable[[], date],
        clock: Callable[[], datetime],
    ):
        self._store = store
        self._make_source = make_source
        self._has_history = has_history
        self._today = today
        self._clock = clock

    def fetch_new(self, since: date, exclude_ids: set[str]) -> FetchResult:
        accounts = self._accounts()
        results: list[FetchResult] = []
        errors: list[Exception] = []
        for acc in accounts:
            try:
                source = self._make_source(acc)
                result = source.fetch_new(self._since_for(acc, since),
                                          self._bare_ids(exclude_ids, acc.key))
            except GoogleAuthError as exc:
                self._store.mark_needs_sign_in(acc.key, str(exc))
                errors.append(exc)
                continue
            except Exception as exc:  # one account's outage must not sink the others
                self._store.mark_error(acc.key, f"{type(exc).__name__}: {exc}")
                errors.append(exc)
                continue
            self._store.mark_ok(acc.key, self._clock())
            results.append(self._prefixed(acc.key, result))
        if not results:
            raise next((e for e in errors if not isinstance(e, GoogleAuthError)), errors[0])
        return self._merge(results)

    def fetch_ids(self, ids: set[str]) -> FetchResult:
        accounts = self._accounts()
        results: list[FetchResult] = []
        non_auth: list[Exception] = []
        targeted = 0
        for acc in accounts:
            bare = self._bare_ids(ids, acc.key)
            if not bare:
                continue
            targeted += 1
            try:
                result = self._make_source(acc).fetch_ids(bare)
            except GoogleAuthError as exc:
                self._store.mark_needs_sign_in(acc.key, str(exc))
                results.append(self._unavailable(acc.key, bare, EXPIRED_REASON))
                continue
            except Exception as exc:
                non_auth.append(exc)
                results.append(self._unavailable(acc.key, bare, f"{type(exc).__name__}: {exc}"))
                continue
            results.append(self._prefixed(acc.key, result))
        if targeted and len(non_auth) == targeted:
            raise non_auth[0]
        return self._merge(results)

    def _since_for(self, acc: Account, since: date) -> date:
        """Per-account floor: a lagging account (signed out / erroring) must not skip its gap."""
        floor = since
        if not self._has_history(f"{acc.key}:"):
            floor = min(floor, self._today() - DEFAULT_BACKFILL)
        if acc.last_fetched is not None:
            floor = min(floor, acc.last_fetched.date())
        return floor

    def _accounts(self) -> list[Account]:
        accounts = self._store.list()
        if not accounts:
            raise GoogleAuthError(NO_ACCOUNT_MESSAGE)
        return accounts

    @staticmethod
    def _bare_ids(ids: set[str], key: str) -> set[str]:
        out = set()
        for sid in ids:
            k, msg = split_source_id(sid)
            if k == key and msg:
                out.add(msg)
        return out

    @staticmethod
    def _unavailable(key: str, bare: set[str], reason: str) -> FetchResult:
        return FetchResult(problems=[
            FetchProblem(source_id=join_source_id(key, m), meeting_title="", meeting_date=None,
                         email_time=None, kind="unavailable", reason=reason)
            for m in sorted(bare)
        ])

    @staticmethod
    def _prefixed(key: str, r: FetchResult) -> FetchResult:
        return FetchResult(
            transcripts=[t.model_copy(update={"source_id": join_source_id(key, t.source_id)})
                         for t in r.transcripts],
            problems=[p.model_copy(update={"source_id": join_source_id(key, p.source_id)})
                      for p in r.problems],
            filtered_ids=[join_source_id(key, i) for i in r.filtered_ids],
        )

    @staticmethod
    def _merge(results: list[FetchResult]) -> FetchResult:
        transcripts = [t for r in results for t in r.transcripts]
        transcripts.sort(key=lambda t: (t.meeting_date, t.email_time))
        return FetchResult(
            transcripts=transcripts,
            problems=[p for r in results for p in r.problems],
            filtered_ids=[i for r in results for i in r.filtered_ids],
        )
