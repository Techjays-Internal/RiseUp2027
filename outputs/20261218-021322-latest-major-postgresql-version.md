# Latest major PostgreSQL version

**PostgreSQL 18** is the latest major version I found. It was released on **25 September 2025**. The PostgreSQL Global Development Group announced it that day [1]. Phoronix [2] and Better Stack [3] both report the same date.

Main features of the release:
- A new asynchronous I/O subsystem, with up to 3× faster reads from storage in some scenarios.
- Planner statistics that are kept through major-version upgrades.
- Skip-scan lookups on multicolumn B-tree indexes.
- Virtual generated columns.
- The `uuidv7()` function.
- OAuth 2.0 authentication.
- Temporal constraints.

All of these are in the official announcement [1].

Caveats:
- Today is 2026-12-18. PostgreSQL ships one major version a year, so PostgreSQL 19 would normally come out around September 2026. My search only checked PostgreSQL 18, so I can't rule out that a newer major version exists. I didn't search for PostgreSQL 19 or fetch the postgresql.org versioning or release-notes pages.
- PostgreSQL 18 has had minor releases since 18.0. Those don't change the major version.

## Sources

1. [PostgreSQL 18 Released!](https://www.postgresql.org/about/news/postgresql-18-released-3142/)
2. [PostgreSQL 18.0 Released With Async I/O (Phoronix)](https://www.phoronix.com/news/PostgreSQL-18-Released)
3. [What's New in PostgreSQL 18 - Better Stack](https://betterstack.com/community/guides/databases/postgresql-18-new-features/)
