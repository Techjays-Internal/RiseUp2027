import pytest

from pepsight.tools.registry import execute_tool
from pepsight.tools.sql_tools import MAX_ROWS, QueryRejected, format_rows, validate_sql


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT 1",
        "  select count(*) from practice_master;  ",
        "WITH x AS (SELECT 1) SELECT * FROM x",
    ],
)
def test_validate_sql_accepts_single_read_queries(sql):
    assert validate_sql(sql).lower().startswith(("select", "with"))


def test_validate_sql_strips_trailing_semicolon():
    assert validate_sql("SELECT 1;") == "SELECT 1"


@pytest.mark.parametrize(
    "sql, reason",
    [
        ("", "empty"),
        ("DELETE FROM practice_master", "read-only"),
        ("UPDATE users SET name = 'x'", "read-only"),
        ("DROP TABLE practice_master", "read-only"),
        ("SELECT 1; DELETE FROM practice_master", "one statement"),
    ],
)
def test_validate_sql_rejects_writes_and_multiple_statements(sql, reason):
    with pytest.raises(QueryRejected, match=reason):
        validate_sql(sql)


def test_format_rows_renders_header_rows_and_count():
    text = format_rows(["plan", "count"], [("Pro", 12), ("Basic", None)], truncated=False)
    assert text.splitlines() == ["plan | count", "Pro | 12", "Basic | NULL", "2 rows"]


def test_format_rows_reports_empty_result_with_columns():
    assert format_rows(["id"], [], truncated=False) == "0 rows. Columns: id"


def test_format_rows_flags_truncation():
    text = format_rows(["id"], [(i,) for i in range(MAX_ROWS)], truncated=True)
    assert "truncated" in text.splitlines()[-1]


def test_execute_tool_rejects_write_without_touching_database():
    result = execute_tool(None, "run_query", {"sql": "DELETE FROM practice_master"})
    assert result.is_error
    assert "read-only" in result.content


def test_execute_tool_requires_sql_argument():
    result = execute_tool(None, "run_query", {})
    assert result.is_error


def test_execute_tool_unknown_tool_is_error():
    result = execute_tool(None, "drop_everything", {})
    assert result.is_error
    assert "Unknown tool" in result.content


class FakeCursor:
    def __init__(self, rows):
        self._rows = rows
        self.description = [type("Col", (), {"name": "table_name"})()]

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def execute(self, sql):
        pass

    def fetchmany(self, size):
        return self._rows[:size]

    def fetchall(self):
        return list(self._rows)


class FakeConn:
    def __init__(self, rows):
        self._rows = rows

    def cursor(self):
        return FakeCursor(self._rows)


def test_list_tables_returns_every_table_beyond_row_cap():
    rows = [(f"table_{i:03d}",) for i in range(104)]

    result = execute_tool(FakeConn(rows), "list_tables", {})

    lines = result.content.splitlines()
    assert lines[-1] == "104 rows"
    assert "table_103" in result.content


def test_run_query_still_caps_rows():
    rows = [(i,) for i in range(104)]

    result = execute_tool(FakeConn(rows), "run_query", {"sql": "SELECT 1"})

    lines = result.content.splitlines()
    assert len(lines) == MAX_ROWS + 2
    assert "truncated" in lines[-1]
