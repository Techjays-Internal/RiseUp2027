"""Shared retrieval on PostgreSQL: the reading side.

Two ranked lists over the same eligible mail:

- words: BM25, computed in SQL. PostgreSQL cuts and stems the query the
  same way it cut and stemmed the stored mail (`search`, a tsvector of
  subject, body and quoted text). A mail needs only one of the query's
  words. PostgreSQL's own `ts_rank` is not used: it does not know how
  rare a word is, so on a long query the common words decide. Measured
  on case A1: the mail that matters was 558th by `ts_rank_cd` and 30th
  by BM25.
- meaning: exact cosine distance between stored vectors and the query
  vector. No approximate index, so the order never varies.

Eligibility comes first on both paths. For the vector path it is in the
WHERE clause, before ORDER BY and LIMIT. For BM25 it is the first step:
how rare a word is and how long mail is on average are counted over the
eligible mail only, so mail the run may not see changes no score.
Ties are broken by message id.
"""

from collections.abc import Sequence
from typing import Any

import psycopg

from utility_driven_rag_agent.gathering.application import pipeline
from utility_driven_rag_agent.gathering.domain import mail
from utility_driven_rag_agent.gathering.domain import retrieval
from utility_driven_rag_agent.gathering.infrastructure.postgres import (
    connection,
)
from utility_driven_rag_agent.gathering.infrastructure.postgres import (
    mail_store,
)

# The same test on every path. `m` is source_mail.
_ELIGIBLE = """
    m.mailbox = %(mailbox)s
    AND m.access_scope = ANY(%(scopes)s)
    AND (%(cutoff)s::timestamptz IS NULL
         OR m.sent_at < %(cutoff)s::timestamptz)
    AND (%(snapshot)s::text[] IS NULL
         OR m.message_id = ANY(%(snapshot)s::text[]))
    AND NOT (m.message_id = ANY(%(excluded)s::text[]))
"""

# BM25 with the formula of `domain/mail.py`:
#   score = sum over the query's words found in the mail of
#           rarity * tf * (k1 + 1) / (tf + k1 * (1 - b + b * length / average))
#   rarity = ln(1 + (mails - mails_with_word + 0.5) / (mails_with_word + 0.5))
# `tf` is how often the word is in the mail, `length` is the mail's word
# count. A tsvector keeps at most 256 places of one word in one mail.
_BY_TEXT = f"""
    WITH asked AS (
        SELECT DISTINCT lexeme
        FROM unnest(to_tsvector('english', %(query)s))
    ),
    eligible AS MATERIALIZED (
        SELECT m.message_id, m.search
        FROM source_mail m
        WHERE {_ELIGIBLE}
    ),
    terms AS MATERIALIZED (
        SELECT e.message_id, t.lexeme, cardinality(t.positions) AS tf
        FROM eligible e
        CROSS JOIN LATERAL unnest(e.search) AS t(lexeme, positions, weights)
    ),
    lengths AS (
        SELECT message_id, sum(tf)::float8 AS length
        FROM terms
        GROUP BY message_id
    ),
    totals AS (
        SELECT
            (SELECT count(*) FROM eligible)::float8 AS mails,
            greatest(
                (SELECT coalesce(sum(length), 0) FROM lengths)
                / greatest((SELECT count(*) FROM eligible), 1),
                1
            ) AS average
    ),
    hits AS (
        SELECT message_id, lexeme, tf
        FROM terms
        WHERE lexeme IN (SELECT lexeme FROM asked)
    ),
    rarity AS (
        SELECT h.lexeme,
               ln(1 + (t.mails - count(*) + 0.5) / (count(*) + 0.5)) AS idf
        FROM hits h, totals t
        GROUP BY h.lexeme, t.mails
    )
    SELECT h.message_id,
           sum(
               r.idf * h.tf * (%(k1)s::float8 + 1)
               / (h.tf + %(k1)s::float8 * (
                   1 - %(b)s::float8
                   + %(b)s::float8 * l.length / t.average
               ))
           ) AS score
    FROM hits h
    JOIN rarity r USING (lexeme)
    JOIN lengths l USING (message_id),
    totals t
    GROUP BY h.message_id
    ORDER BY score DESC, h.message_id
    LIMIT %(limit)s
"""

_BY_VECTOR = f"""
    SELECT m.message_id,
           1 - (v.embedding <=> %(vector)s::vector) AS score
    FROM mail_vector v
    JOIN source_mail m USING (message_id)
    WHERE v.model = %(model)s AND {_ELIGIBLE}
    ORDER BY v.embedding <=> %(vector)s::vector, m.message_id
    LIMIT %(limit)s
"""

_FETCH = f"""
    SELECT m.message_id, m.thread_id, m.sender, m.recipients, m.cc,
           m.subject, m.body, m.quoted,
           to_char(m.sent_at AT TIME ZONE 'UTC',
                   'YYYY-MM-DD"T"HH24:MI:SS"Z"') AS sent_at
    FROM source_mail m
    WHERE m.message_id = ANY(%(ids)s::text[]) AND {_ELIGIBLE}
"""


def _eligible(eligible: retrieval.Eligibility) -> dict[str, Any]:
    return {
        "mailbox": eligible.mailbox,
        "scopes": list(eligible.access_scopes),
        "cutoff": eligible.cutoff,
        "snapshot": (
            list(eligible.snapshot_ids)
            if eligible.snapshot_ids is not None
            else None
        ),
        "excluded": list(eligible.excluded_ids),
    }


class PostgresMailSearch:
    """Implements `pipeline.MailSearch` on a read-only connection."""

    def __init__(
        self, database: connection.Connection, *, embedding_model: str
    ) -> None:
        """Initializes the search.

        Args:
            database: An open connection. Read-only is enough.
            embedding_model: Whose vectors the vector path compares.
        """
        self._database = database
        self._model = embedding_model

    def _rows(self, query: str, values: dict[str, Any]) -> list[dict[str, Any]]:
        try:
            # As bytes: the query text is fixed in this module.
            return self._database.execute(query.encode(), values).fetchall()
        except psycopg.Error as problem:
            raise pipeline.SearchError(
                f"{type(problem).__name__}: {problem}"
            ) from problem

    def by_text(
        self, query: str, eligible: retrieval.Eligibility, limit: int
    ) -> list[retrieval.Hit]:
        """Ranks eligible mail by its words, with BM25."""
        found = self._rows(
            _BY_TEXT,
            _eligible(eligible)
            | {
                "query": query,
                "limit": limit,
                "k1": retrieval.BM25_K1,
                "b": retrieval.BM25_B,
            },
        )
        return [
            retrieval.Hit(
                message_id=row["message_id"], rank=rank, score=row["score"]
            )
            for rank, row in enumerate(found, start=1)
        ]

    def by_vector(
        self,
        vector: Sequence[float],
        eligible: retrieval.Eligibility,
        limit: int,
    ) -> list[retrieval.Hit]:
        """Ranks eligible mail by exact cosine to the query vector."""
        found = self._rows(
            _BY_VECTOR,
            _eligible(eligible)
            | {
                "vector": mail_store.vector_text(vector),
                "model": self._model,
                "limit": limit,
            },
        )
        return [
            retrieval.Hit(
                message_id=row["message_id"], rank=rank, score=row["score"]
            )
            for rank, row in enumerate(found, start=1)
        ]

    def fetch(
        self, message_ids: Sequence[str], eligible: retrieval.Eligibility
    ) -> list[mail.Message]:
        """Returns the eligible mails among the ids, in the ids' order."""
        found = self._rows(
            _FETCH, _eligible(eligible) | {"ids": list(message_ids)}
        )
        by_id = {
            row["message_id"]: mail.Message(
                id=row["message_id"],
                thread_id=row["thread_id"],
                sent_at=row["sent_at"],
                sender=row["sender"],
                to=tuple(row["recipients"]),
                cc=tuple(row["cc"]),
                subject=row["subject"],
                body=row["body"],
                quoted=row["quoted"],
            )
            for row in found
        }
        return [
            by_id[message_id]
            for message_id in message_ids
            if message_id in by_id
        ]
