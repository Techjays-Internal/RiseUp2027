# Latest major PostgreSQL version

**Answer:** The latest major version of PostgreSQL is **PostgreSQL 19**, released on **November 19, 2026** by the PostgreSQL Global Development Group [1][2]. Today is December 18, 2026, so this is the current major release.

**Key findings**
- The official PostgreSQL press release is dated November 19, 2026 and announces PostgreSQL 19 as "the latest version of the world's most advanced open source database" [1].
- The official release notes index lists "November 19, 2026: PostgreSQL 19 Released!" with version 19.0 at the top [2].
- Phoronix independently reports that PostgreSQL 19.0 shipped that day, after running weeks behind schedule [3].
- Highlights include the REPACK command (with CONCURRENTLY), pg_plan_advice, logical replication of sequences, and WAIT FOR LSN for read-your-writes on standbys [1]. JIT is now disabled by default [1][4].
- Upgrading from earlier versions requires dump/restore, pg_upgrade, or logical replication, and the release includes compatibility changes such as removing RADIUS support [4].
- The previous major version, PostgreSQL 18, was announced as "the latest version" in its official press release [5]. The search result showed its date as September 25, 2025, but the fetched page text did not display the date, so treat that date as less directly verified.

**Caveats**
- The November date is later than PostgreSQL's usual September schedule. Phoronix attributes the delay to a surge in AI/LLM-generated bug reports and security issues [3]. This does not change which version is latest, but it is unusual.
- Minor-release cadence is also changing: from February 2027, minor updates will ship every two months [4].
- Some third-party aggregators also list PostgreSQL 19; I relied on the official pages for the release date.

## Sources

1. [PostgreSQL 19 Released! (PostgreSQL Global Development Group)](https://www.postgresql.org/about/news/postgresql-19-released-3449/)
2. [PostgreSQL: Release Notes](https://www.postgresql.org/docs/release/)
3. [PostgreSQL 19 Released With More Performance Improvements (Phoronix)](https://www.phoronix.com/news/PostgreSQL-19-Released)
4. [Postgresql Release Notes (Releasebot aggregator)](https://releasebot.io/updates/postgresql)
5. [PostgreSQL 18 Released! (PostgreSQL Global Development Group)](https://www.postgresql.org/about/news/postgresql-18-released-3142/)
