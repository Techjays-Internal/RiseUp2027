"""Says whether this machine can run the arm evals, one line per need.

    make evals-ready

Reads only. For each thing an arm run needs it prints `ok` or `MISSING`,
and for a missing one the command that provides it. Exit code 1 when
something is missing.
"""

import json
import sys
import urllib.error
import urllib.request

from utility_driven_rag_agent import agent_cli
from utility_driven_rag_agent.gathering.infrastructure.postgres import (
    connection,
)
from utility_driven_rag_agent.gathering.infrastructure.postgres import (
    memory_store as postgres_memory,
)
from utility_driven_rag_agent.runtime import settings

SNAPSHOT = "dev-500-v7"
_OLLAMA = "ollama:"


class Checks:
    """Prints each check as it is made and remembers whether one failed."""

    def __init__(self) -> None:
        """Starts with nothing missing."""
        self.missing = 0

    def say(self, ok: bool, what: str, fix: str = "") -> bool:
        """Prints one check. Returns `ok`."""
        print(f"{'ok      ' if ok else 'MISSING '} {what}")
        if not ok:
            self.missing += 1
            if fix:
                print(f"         fix: {fix}")
        return ok


def _local_models(base_url: str) -> set[str] | None:
    """The names of the models Ollama holds, or None when it is not up."""
    address = base_url.removesuffix("/").removesuffix("/v1") + "/api/tags"
    try:
        with urllib.request.urlopen(address, timeout=5) as reply:
            listed = json.loads(reply.read())
    except urllib.error.URLError, TimeoutError, ValueError:
        return None
    names = {str(one["name"]) for one in listed.get("models", [])}
    return names | {name.removesuffix(":latest") for name in names}


def _models(config: settings.Settings, checks: Checks) -> None:
    fake = config.llm_model == "test" or config.embed_model == "test"
    checks.say(
        not fake,
        f"model settings: LLM_MODEL={config.llm_model}, "
        f"EMBED_MODEL={config.embed_model}",
        "`test` is a fake model. In .env set "
        "LLM_MODEL=ollama:gemma4-e4b-8k and "
        "EMBED_MODEL=ollama:embeddinggemma (see .env.example)",
    )
    held = _local_models(config.ollama_base_url)
    if not checks.say(
        held is not None,
        f"Ollama answers at {config.ollama_base_url}",
        "start Ollama (`ollama serve`)",
    ):
        return
    assert held is not None
    wanted = {
        "the writer's model": config.llm_model,
        "the embedding model": config.embed_model,
    }
    for role, setting in wanted.items():
        if not setting.startswith(_OLLAMA):
            continue
        name = setting.removeprefix(_OLLAMA)
        checks.say(
            name in held,
            f"{role} {name} is in Ollama",
            f"`ollama pull {name}`, or for gemma4-e4b-8k see "
            '"Choosing the model" in README.md',
        )
    # Only arm F asks the decision model, so its absence is not a cross.
    decision = config.decision_model
    print(
        f"{'ok      ' if decision in held else 'note    '} "
        f"arm F's decision model {decision} "
        f"{'is' if decision in held else 'is not'} in Ollama "
        "(needed by arm F only)"
    )


def _database(config: settings.Settings, checks: Checks) -> None:
    where = connection.described(config.database_url)
    try:
        opened = connection.connect(config.database_url, read_only=True)
    except connection.DatabaseUnavailableError:
        checks.say(
            False,
            f"PostgreSQL answers at {where}",
            "`make db` in its own terminal, then `make migrate` and "
            "`make ingest` once",
        )
        return
    checks.say(
        True,
        f"PostgreSQL answers at {where}",
    )
    row = opened.execute("SELECT count(*) AS mails FROM source_mail").fetchone()
    mails = int(row["mails"]) if row else 0
    checks.say(
        mails > 0,
        f"the mailbox is in the database ({mails:,} mails)",
        "`make migrate`, then `make ingest`",
    )
    row = opened.execute("SELECT count(*) AS mails FROM mail_vector").fetchone()
    vectors = int(row["mails"]) if row else 0
    checks.say(
        vectors > 0,
        f"the mails have vectors ({vectors:,})",
        "`make ingest` with EMBED_MODEL set",
    )
    try:
        _, ids = agent_cli.frozen_snapshot(
            postgres_memory.PostgresMemoryStore(opened), SNAPSHOT
        )
    except agent_cli.SnapshotError as problem:
        checks.say(
            False,
            f"memory snapshot {SNAPSHOT} is in the database ({problem})",
            f"`make snapshot-load FILE=evals/snapshots/export/{SNAPSHOT}.json`",
        )
        return
    checks.say(
        True,
        f"memory snapshot {SNAPSHOT} is in the database ({len(ids)} mails)",
    )


def main() -> None:
    """Prints every check and exits 1 when one is missing."""
    config = settings.load()
    checks = Checks()
    _models(config, checks)
    _database(config, checks)
    print()
    if checks.missing:
        print(f"{checks.missing} missing. The arm evals will not run yet.")
        sys.exit(1)
    print("Ready: `make evals ARM=A SET=all SNAPSHOT=dev-500-v7`")


if __name__ == "__main__":
    main()
