"""SQLite meeting archive with an FTS5 full-text index over transcript lines."""
import re
import sqlite3
from datetime import date
from pathlib import Path

from standup_copilot.domain.entities.meeting_record import (
    MeetingRecord,
    MeetingSummary,
    TranscriptLine,
    speaker_of,
    split_lines,
)
from standup_copilot.domain.repositories.meeting_archive import MeetingArchive

_WORD = re.compile(r"[A-Za-z0-9]+")

_SCHEMA = """
CREATE TABLE IF NOT EXISTS meetings (
    id TEXT PRIMARY KEY,
    slug TEXT NOT NULL,
    title TEXT NOT NULL,
    meeting_date TEXT NOT NULL,
    speakers TEXT NOT NULL,
    line_count INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS lines (
    meeting_id TEXT NOT NULL,
    line INTEGER NOT NULL,
    text TEXT NOT NULL,
    PRIMARY KEY (meeting_id, line)
);
CREATE VIRTUAL TABLE IF NOT EXISTS lines_fts USING fts5(
    text, meeting_id UNINDEXED, line UNINDEXED, tokenize = 'porter unicode61'
);
"""


def fts_query(query: str) -> str:
    """Words of ``query`` OR'ed and quoted, so user text can never be FTS syntax."""
    words = _WORD.findall(query)
    return " OR ".join(f'"{w}"' for w in words)


class SqliteMeetingArchive(MeetingArchive):
    def __init__(self, path: Path | str) -> None:
        if str(path) != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(path), check_same_thread=False)
        self._conn.executescript(_SCHEMA)

    def close(self) -> None:
        self._conn.close()

    def add(self, record: MeetingRecord) -> str:
        lines = split_lines(record.transcript)
        speakers: list[str] = []
        for text in lines:
            who = speaker_of(text)
            if who and who not in speakers:
                speakers.append(who)
        mid = record.id
        with self._conn:
            self._conn.execute("DELETE FROM lines WHERE meeting_id = ?", (mid,))
            self._conn.execute("DELETE FROM lines_fts WHERE meeting_id = ?", (mid,))
            self._conn.execute(
                "INSERT OR REPLACE INTO meetings VALUES (?, ?, ?, ?, ?, ?)",
                (mid, record.meeting_slug, record.meeting_title,
                 record.meeting_date.isoformat(), "\n".join(speakers), len(lines)))
            rows = [(mid, i, text) for i, text in enumerate(lines, start=1)]
            self._conn.executemany("INSERT INTO lines VALUES (?, ?, ?)", rows)
            self._conn.executemany(
                "INSERT INTO lines_fts (meeting_id, line, text) VALUES (?, ?, ?)", rows)
        return mid

    def list_meetings(self, meeting_slug=None, since=None, until=None) -> list[MeetingSummary]:
        sql = "SELECT id, slug, title, meeting_date, line_count, speakers FROM meetings WHERE 1=1"
        params: list = []
        if meeting_slug:
            sql += " AND slug = ?"
            params.append(meeting_slug)
        if since:
            sql += " AND meeting_date >= ?"
            params.append(since.isoformat())
        if until:
            sql += " AND meeting_date <= ?"
            params.append(until.isoformat())
        sql += " ORDER BY meeting_date, id"
        return [
            MeetingSummary(id=r[0], meeting_slug=r[1], meeting_title=r[2],
                           meeting_date=date.fromisoformat(r[3]), line_count=r[4],
                           speakers=[s for s in r[5].split("\n") if s])
            for r in self._conn.execute(sql, params)
        ]

    def search(self, query: str, meeting_slug=None, limit: int = 20) -> list[TranscriptLine]:
        match = fts_query(query)
        if not match or limit < 1:
            return []
        sql = ("SELECT f.meeting_id, m.meeting_date, f.line, f.text "
               "FROM lines_fts f JOIN meetings m ON m.id = f.meeting_id "
               "WHERE lines_fts MATCH ?")
        params: list = [match]
        if meeting_slug:
            sql += " AND m.slug = ?"
            params.append(meeting_slug)
        sql += " ORDER BY bm25(lines_fts), m.meeting_date, f.line LIMIT ?"
        params.append(limit)
        return [
            TranscriptLine(meeting_id=r[0], meeting_date=date.fromisoformat(r[1]),
                           line=int(r[2]), text=r[3])
            for r in self._conn.execute(sql, params)
        ]

    def read(self, meeting_id: str, start: int = 1, end: int | None = None):
        row = self._conn.execute(
            "SELECT meeting_date FROM meetings WHERE id = ?", (meeting_id,)).fetchone()
        if row is None:
            return None
        day = date.fromisoformat(row[0])
        sql = "SELECT line, text FROM lines WHERE meeting_id = ? AND line >= ?"
        params: list = [meeting_id, start]
        if end is not None:
            sql += " AND line <= ?"
            params.append(end)
        sql += " ORDER BY line"
        return [TranscriptLine(meeting_id=meeting_id, meeting_date=day, line=r[0], text=r[1])
                for r in self._conn.execute(sql, params)]
