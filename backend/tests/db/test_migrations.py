from typing import Any

import psycopg
from psycopg import errors
import pytest

from utility_driven_rag_agent.gathering.infrastructure.postgres import (
    connection,
)
from utility_driven_rag_agent.gathering.infrastructure.postgres import (
    migrations,
)


def _schema(database: connection.Connection) -> dict[str, list[Any]]:
    """Everything the migrations made, in a form two runs can compare."""
    queries = {
        "columns": """
            SELECT table_name, column_name, data_type, udt_name,
                   is_nullable, column_default, is_generated
            FROM information_schema.columns
            WHERE table_schema = 'public'
            ORDER BY table_name, ordinal_position
        """,
        "indexes": """
            SELECT indexname, indexdef FROM pg_indexes
            WHERE schemaname = 'public' ORDER BY indexname
        """,
        "triggers": """
            SELECT tgname, tgrelid::regclass::text AS on_table
            FROM pg_trigger WHERE NOT tgisinternal ORDER BY tgname
        """,
        "constraints": """
            SELECT conname, contype::text, conrelid::regclass::text AS on_table
            FROM pg_constraint
            WHERE connamespace = 'public'::regnamespace ORDER BY conname
        """,
        "extensions": "SELECT extname FROM pg_extension ORDER BY extname",
        "migrations": """
            SELECT version, name, checksum, applied_at
            FROM schema_migrations ORDER BY version
        """,
    }
    return {
        name: database.execute(query.encode()).fetchall()
        for name, query in queries.items()
    }


def _insert(database: connection.Connection, message_id: str = "m-1") -> None:
    database.execute(
        """
        INSERT INTO source_mail (
            message_id, mailbox, access_scope, thread_id, sent_at, sender,
            recipients, cc, subject, body, quoted, source_hash
        ) VALUES (
            %s, 'germany-c', 'owner', 't-1', '2002-06-12T20:59:52Z',
            'ed@example.com', ARRAY['chris@example.com'], ARRAY[]::text[],
            'Payment to Dominion', 'No - do not pay.',
            'I am requesting a wire.', 'hash'
        )
        """,
        (message_id,),
    )


def test_an_empty_database_gets_the_whole_schema(
    empty_database: connection.Connection,
):
    applied = migrations.apply(empty_database)

    assert applied == [one.name for one in migrations.available()]
    assert applied[0] == "0001_source_mail"
    found = _schema(empty_database)
    tables = {row["table_name"] for row in found["columns"]}
    assert {"source_mail", "mail_vector", "schema_migrations"} <= tables
    assert {"extname": "vector"} in found["extensions"]


def test_applying_twice_changes_nothing(
    empty_database: connection.Connection,
):
    migrations.apply(empty_database)
    before = _schema(empty_database)

    again = migrations.apply(empty_database)

    assert again == []
    assert _schema(empty_database) == before
    assert len(before["migrations"]) == len(migrations.available())


def test_migration_files_are_numbered_without_gaps_or_repeats():
    versions = [one.version for one in migrations.available()]

    assert versions == [f"{n:04d}" for n in range(1, len(versions) + 1)]


def test_an_applied_migration_that_was_edited_is_refused(
    database: connection.Connection,
):
    database.execute("UPDATE schema_migrations SET checksum = 'other'")

    with pytest.raises(migrations.ChangedMigrationError, match="0001"):
        migrations.apply(database)


def test_a_failed_migration_leaves_nothing_behind(
    empty_database: connection.Connection, monkeypatch: pytest.MonkeyPatch
):
    good = migrations.available()
    broken = migrations.Migration(
        version="9999", name="9999_broken", sql="CREATE TABLE x (; "
    )
    monkeypatch.setattr(migrations, "available", lambda: [*good, broken])

    with pytest.raises(psycopg.Error):
        migrations.apply(empty_database)

    tables = empty_database.execute(
        "SELECT count(*) AS n FROM pg_tables WHERE schemaname = 'public'"
    ).fetchone()
    assert tables is not None
    assert tables["n"] == 0


def test_cosine_distance_works(database: connection.Connection):
    row = database.execute(
        "SELECT '[1,0,0]'::vector <=> '[0,1,0]'::vector AS apart, "
        "'[1,0,0]'::vector <=> '[2,0,0]'::vector AS same"
    ).fetchone()

    assert row is not None
    assert row["apart"] == pytest.approx(1.0)
    assert row["same"] == pytest.approx(0.0)


def test_a_vector_of_another_size_is_refused(
    database: connection.Connection,
):
    _insert(database)

    with pytest.raises(errors.DataException):
        database.execute(
            "INSERT INTO mail_vector VALUES ('m-1', 'model', 'h', '[1,2,3]')"
        )


def test_a_vector_needs_its_mail(database: connection.Connection):
    vector = "[" + ",".join(["0.1"] * 768) + "]"

    with pytest.raises(errors.ForeignKeyViolation):
        database.execute(
            "INSERT INTO mail_vector VALUES ('m-none', 'model', 'h', %s)",
            (vector,),
        )


@pytest.mark.parametrize(
    "statement",
    [
        "UPDATE source_mail SET body = 'changed'",
        "UPDATE source_mail SET access_scope = 'everyone'",
        "DELETE FROM source_mail",
        "TRUNCATE source_mail CASCADE",
    ],
)
def test_source_mail_cannot_be_changed_or_removed(
    database: connection.Connection, statement: str
):
    _insert(database)
    database.commit()

    with pytest.raises(errors.RaiseException, match="immutable"):
        # As bytes: psycopg's types take a str only when it is a literal.
        database.execute(statement.encode())
    database.rollback()

    row = database.execute("SELECT body FROM source_mail").fetchone()
    assert row == {"body": "No - do not pay."}


def test_the_same_message_id_cannot_be_stored_twice(
    database: connection.Connection,
):
    _insert(database)

    with pytest.raises(errors.UniqueViolation):
        _insert(database)


def test_full_text_finds_words_and_ranks_the_subject_above_quoted_text(
    database: connection.Connection,
):
    _insert(database, "m-subject")
    database.execute(
        """
        INSERT INTO source_mail (
            message_id, mailbox, access_scope, thread_id, sent_at, sender,
            recipients, cc, subject, body, quoted, source_hash
        ) VALUES (
            'm-quoted', 'germany-c', 'owner', 't-2', '2002-06-13T00:00:00Z',
            'a@example.com', ARRAY[]::text[], ARRAY[]::text[],
            'Lunch', 'See you there.', 'The payment to Dominion is late.',
            'hash'
        )
        """
    )

    found = database.execute(
        """
        SELECT message_id FROM source_mail, to_tsquery('english', 'payments')
            AS query
        WHERE search @@ query
        ORDER BY ts_rank_cd(search, query) DESC, message_id
        """
    ).fetchall()

    assert [row["message_id"] for row in found] == ["m-subject", "m-quoted"]


def test_no_server_is_a_clear_error_without_the_password():
    url = "postgresql://someone:s3cret@127.0.0.1:1/nothing"

    with pytest.raises(connection.DatabaseUnavailableError) as raised:
        connection.connect(url)

    assert "127.0.0.1:1/nothing" in str(raised.value)
    assert "s3cret" not in str(raised.value)
    assert "make db" in str(raised.value)


def test_a_database_url_is_described_without_its_password():
    url = "postgresql://someone:secret-word@db.example:5544/mail"

    assert connection.described(url) == "db.example:5544/mail"
