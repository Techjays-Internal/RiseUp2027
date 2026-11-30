"""Data sources behind one interface, and the workspace that holds them.

- `SqlSource`: any database SQLAlchemy can reach by URL (SQLite now; Postgres and MySQL with their
  drivers). Read-only at the connection (SQLite `mode=ro`; a read-only session elsewhere), plus a
  single-SELECT check.
- `FileSource`: a folder of CSV, JSON lines or Parquet files, loaded into the workspace's in-memory
  DuckDB as `<source>.<file stem>`.

Every file source and every saved result (`scratch.<name>`) lives in one DuckDB, so the agent can join
across sources there: query a SQL source with `save_as`, then join `scratch.<name>` with a file source.
After loading, DuckDB's access to the outside filesystem is switched off and the setting locked.
"""

from __future__ import annotations

import datetime as dt
import decimal
import re
import sqlite3
import tomllib
from pathlib import Path
from typing import Any

import duckdb
import sqlalchemy as sa

MAX_ROWS = 50  # rows shown to the model per query
SAVE_LIMIT = 100_000  # rows kept by save_as
SAMPLE_ROWS = 3
FILE_READERS = {".csv": "read_csv_auto", ".jsonl": "read_json_auto", ".json": "read_json_auto",
                ".parquet": "read_parquet"}
NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,62}$")


class ToolError(Exception):
    """A failure the model can act on; its message says what to do next."""


def _single_select(sql: str) -> str:
    text = sql.strip().rstrip(";").strip()
    if ";" in text:
        raise ToolError("Send one statement at a time (no ';' inside the query).")
    if not re.match(r"(?is)^(select|with)\b", text):
        raise ToolError("Only read-only SELECT (or WITH ... SELECT) queries are allowed.")
    return text


def _plain(value: Any) -> Any:
    if isinstance(value, decimal.Decimal):
        return float(value)
    if isinstance(value, (dt.date, dt.datetime)):
        return value.isoformat()
    return value


class SqlSource:
    kind = "sql"

    def __init__(self, name: str, url: str):
        self.name, self.url = name, url
        if url.startswith("sqlite:///"):
            path = Path(url.removeprefix("sqlite:///")).resolve()
            if not path.exists():
                raise ToolError(f"SQLite file not found for source '{name}': {path}")
            self.engine = sa.create_engine(
                "sqlite://", creator=lambda: sqlite3.connect(f"file:{path}?mode=ro", uri=True,
                                                             check_same_thread=False))
        else:
            self.engine = sa.create_engine(url)
            dialect = self.engine.dialect.name

            @sa.event.listens_for(self.engine, "connect")
            def _read_only(dbapi_con, _record):  # pragma: no cover - needs a server
                cur = dbapi_con.cursor()
                if dialect == "postgresql":
                    cur.execute("SET SESSION CHARACTERISTICS AS TRANSACTION READ ONLY")
                elif dialect in ("mysql", "mariadb"):
                    cur.execute("SET SESSION TRANSACTION READ ONLY")
                cur.close()

    def objects(self) -> list[str]:
        inspector = sa.inspect(self.engine)
        return sorted(inspector.get_table_names() + inspector.get_view_names())

    def _check_object(self, obj: str) -> None:
        if obj not in self.objects():
            raise ToolError(f"No table '{obj}' in source '{self.name}'. Tables: {', '.join(self.objects())}.")

    def count(self, obj: str) -> int:
        self._check_object(obj)
        table = sa.table(obj)
        with self.engine.connect() as con:
            return con.execute(sa.select(sa.func.count()).select_from(table)).scalar_one()

    def describe(self, obj: str) -> dict:
        self._check_object(obj)
        inspector = sa.inspect(self.engine)
        columns = [{"name": c["name"], "type": str(c["type"]), "nullable": c["nullable"]}
                   for c in inspector.get_columns(obj)]
        foreign_keys = [
            {"column": col, "references": f"{fk['referred_table']}.{ref}"}
            for fk in inspector.get_foreign_keys(obj)
            for col, ref in zip(fk["constrained_columns"], fk["referred_columns"])
        ]
        primary_key = inspector.get_pk_constraint(obj).get("constrained_columns", [])
        _, rows, _ = self.query(f'SELECT * FROM "{obj}"', SAMPLE_ROWS)
        names = [c["name"] for c in columns]
        return {"source": self.name, "object": obj, "columns": columns, "primary_key": primary_key,
                "foreign_keys": foreign_keys, "rows": self.count(obj),
                "sample": [dict(zip(names, r)) for r in rows]}

    def query(self, sql: str, limit: int) -> tuple[list[str], list[list], bool]:
        text = _single_select(sql)
        try:
            with self.engine.connect() as con:
                result = con.exec_driver_sql(text)
                rows = result.fetchmany(limit + 1)
                columns = list(result.keys())
                con.rollback()
        except sa.exc.SQLAlchemyError as exc:
            raise ToolError(f"Query failed in source '{self.name}' ({self.engine.dialect.name}): "
                            f"{getattr(exc, 'orig', exc)}") from None
        return columns, [[_plain(v) for v in r] for r in rows[:limit]], len(rows) > limit


class FileSource:
    kind = "files"

    def __init__(self, name: str, path: str | Path):
        self.name, self.path = name, Path(path)
        if not self.path.is_dir():
            raise ToolError(f"Folder not found for source '{name}': {self.path}")
        self.files = {f.stem: f for f in sorted(self.path.iterdir()) if f.suffix.lower() in FILE_READERS}

    def load_into(self, con: duckdb.DuckDBPyConnection) -> None:
        con.execute(f'CREATE SCHEMA IF NOT EXISTS "{self.name}"')
        for stem, file in self.files.items():
            reader = FILE_READERS[file.suffix.lower()]
            con.execute(f'CREATE TABLE "{self.name}"."{stem}" AS SELECT * FROM {reader}(?)', [str(file)])

    def objects(self) -> list[str]:
        return list(self.files)


class Workspace:
    """All sources of one user, the shared DuckDB, and where the data profile is kept."""

    def __init__(self, sources: list, notes: str = "", profile_path: Path | None = None):
        self.sources = {s.name: s for s in sources}
        self.notes = notes
        self.profile_path = Path(profile_path) if profile_path else None
        self.duck = duckdb.connect()
        self.duck.execute("CREATE SCHEMA scratch")
        for source in sources:
            if isinstance(source, FileSource):
                source.load_into(self.duck)
        self.duck.execute("SET enable_external_access = false")
        self.duck.execute("SET lock_configuration = true")

    @classmethod
    def from_config(cls, path: str | Path) -> Workspace:
        path = Path(path)
        config = tomllib.loads(path.read_text())
        base = path.resolve().parent
        sources = []
        for entry in config.get("source", []):
            if entry["kind"] == "sql":
                url = entry["url"]
                if url.startswith("sqlite:///") and not url.startswith("sqlite:////"):
                    url = f"sqlite:///{base / url.removeprefix('sqlite:///')}"
                sources.append(SqlSource(entry["name"], url))
            elif entry["kind"] == "files":
                sources.append(FileSource(entry["name"], base / entry["path"]))
            else:
                raise ValueError(f"Unknown source kind {entry['kind']!r} in {path}")
        workspace = config.get("workspace", {})
        profile = workspace.get("profile")
        return cls(sources, workspace.get("notes", "").strip(), base / profile if profile else None)

    # --- discovery -------------------------------------------------------------------------------
    def _source(self, name: str):
        if name == "scratch":
            return None
        if name not in self.sources:
            raise ToolError(f"No source '{name}'. Sources: {', '.join(self.sources)} "
                            "(and 'scratch' for saved results).")
        return self.sources[name]

    def list_sources(self) -> list[dict]:
        return [{"name": s.name, "kind": s.kind, "objects": s.objects()} for s in self.sources.values()]

    def list_objects(self, source: str) -> list[dict]:
        src = self._source(source)
        if src is None:
            names = [r[0] for r in self.duck.execute(
                "SELECT table_name FROM information_schema.tables WHERE table_schema = 'scratch'").fetchall()]
            return [{"name": n, "rows": self._duck_count("scratch", n)} for n in names]
        if isinstance(src, SqlSource):
            return [{"name": o, "rows": src.count(o)} for o in src.objects()]
        return [{"name": o, "rows": self._duck_count(src.name, o)} for o in src.objects()]

    def _duck_count(self, schema: str, obj: str) -> int:
        return self.duck.execute(f'SELECT COUNT(*) FROM "{schema}"."{obj}"').fetchone()[0]

    def describe(self, source: str, obj: str) -> dict:
        src = self._source(source)
        if isinstance(src, SqlSource):
            return src.describe(obj)
        schema = source
        known = [o["name"] for o in self.list_objects(source)]
        if obj not in known:
            raise ToolError(f"No object '{obj}' in source '{source}'. Objects: {', '.join(known)}.")
        columns = [{"name": r[0], "type": r[1], "nullable": r[2] == "YES"}
                   for r in self.duck.execute(f'DESCRIBE "{schema}"."{obj}"').fetchall()]
        names, rows, _ = self._duck_query(f'SELECT * FROM "{schema}"."{obj}"', SAMPLE_ROWS)
        return {"source": source, "object": obj, "columns": columns, "primary_key": [], "foreign_keys": [],
                "rows": self._duck_count(schema, obj), "sample": [dict(zip(names, r)) for r in rows]}

    # --- queries ---------------------------------------------------------------------------------
    def _duck_query(self, sql: str, limit: int) -> tuple[list[str], list[list], bool]:
        text = _single_select(sql)
        try:
            statements = self.duck.extract_statements(text)
            if len(statements) != 1 or statements[0].type != duckdb.StatementType.SELECT:
                raise ToolError("Only read-only SELECT queries are allowed.")
            cursor = self.duck.cursor()
            result = cursor.execute(text)
            columns = [d[0] for d in result.description]
            rows = result.fetchmany(limit + 1)
        except duckdb.Error as exc:
            raise ToolError(f"Query failed in DuckDB: {exc}") from None
        return columns, [[_plain(v) for v in r] for r in rows[:limit]], len(rows) > limit

    def run_query(self, source: str, sql: str, save_as: str | None) -> dict:
        """Run one read-only query. File sources and `scratch` share one DuckDB, so a query sent to
        any of them may join them all. With `save_as`, the full result (up to SAVE_LIMIT rows) is
        kept as `scratch.<save_as>` for later joins."""
        src = self._source(source)
        if save_as is not None and not NAME_RE.match(save_as):
            raise ToolError("save_as must be a simple name: letters, digits and _ only.")
        limit = SAVE_LIMIT if save_as else MAX_ROWS
        if isinstance(src, SqlSource):
            columns, rows, truncated = src.query(sql, limit)
        else:
            columns, rows, truncated = self._duck_query(sql, limit)
        result = {"columns": columns, "rows": rows[:MAX_ROWS], "row_count": len(rows),
                  "truncated": truncated or len(rows) > MAX_ROWS}
        if save_as:
            self._save(save_as, columns, rows)
            result["saved_as"] = f"scratch.{save_as}"
        return result

    def _save(self, name: str, columns: list[str], rows: list[list]) -> None:
        if not columns:
            raise ToolError("Nothing to save: the query returned no columns.")
        types = []
        for i in range(len(columns)):
            values = [r[i] for r in rows if r[i] is not None]
            if values and all(isinstance(v, bool) for v in values):
                types.append("BOOLEAN")
            elif values and all(isinstance(v, int) for v in values):
                types.append("BIGINT")
            elif values and all(isinstance(v, (int, float)) for v in values):
                types.append("DOUBLE")
            else:
                types.append("VARCHAR")
        cols = ", ".join(f'"{c}" {t}' for c, t in zip(columns, types))
        self.duck.execute(f'CREATE OR REPLACE TABLE scratch."{name}" ({cols})')
        if rows:
            marks = ", ".join("?" for _ in columns)
            self.duck.executemany(f'INSERT INTO scratch."{name}" VALUES ({marks})', rows)

    # --- for evals -------------------------------------------------------------------------------
    def oracle(self) -> duckdb.DuckDBPyConnection:
        """The shared DuckDB with every SQL source copied in as `<source>.<object>`, so expected
        answers can be written as one DuckDB query. Used by the eval runner, never by the agent."""
        for src in self.sources.values():
            if isinstance(src, SqlSource):
                self.duck.execute(f'CREATE SCHEMA IF NOT EXISTS "{src.name}"')
                for obj in src.objects():
                    columns, rows, _ = src.query(f'SELECT * FROM "{obj}"', SAVE_LIMIT)
                    self._save(f"__{src.name}__{obj}", columns, rows)
                    self.duck.execute(f'CREATE OR REPLACE VIEW "{src.name}"."{obj}" AS '
                                      f'SELECT * FROM scratch."__{src.name}__{obj}"')
        return self.duck
