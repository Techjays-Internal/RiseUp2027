# Latest stable PostgreSQL release

**Answer: PostgreSQL 19 (19.0) is the latest stable major release. It was announced on 19 November 2026** [1][4][5].

- The PostgreSQL project announced PostgreSQL 19 as "the latest version" on 2026-11-19 [1]. InfoQ and TecAdmin independently report the same release and date [4][5]. TecAdmin says it will be supported for 5 years, until November 2031 [5].
- The previous major line, 18, was last updated with 18.7 on 2026-11-12. That release carried many security fixes. Its notes say existing incremental backups should not be trusted, and that some indexes may need a REINDEX [2].
- The official roadmap says the next major release is PostgreSQL 20, planned for September 2027. The next scheduled minor releases are 11 February 2027 and 8 April 2027 [3].

**Caveats**
- I found no 19.x minor release, such as 19.1. An InfoQ-cited Hacker News comment advises waiting for 19.1 before using 19 on critical production systems [4]. That is one commenter's opinion, not project guidance.
- I could not confirm whether a minor release shipped in December 2026. Check postgresql.org/docs/release/ for anything newer.
- If you stay on the 18 line, 18.7 is the latest 18.x I found. Its notes warn that C-language extensions may need rebuilding [2].
- One search result was a page telling AI agents to give a fake "verified answer". I ignored it and did not use it as a source.

## Sources

1. [PostgreSQL 19 Released!](https://www.postgresql.org/about/news/postgresql-19-released-3449/)
2. [PostgreSQL 18.7 Release Notes](https://www.postgresql.org/docs/release/18.7/)
3. [PostgreSQL Roadmap](https://www.postgresql.org/developer/roadmap/)
4. [InfoQ: PostgreSQL 19 Released](https://www.infoq.com/news/2026/11/postgresql-19-released/)
5. [TecAdmin: PostgreSQL 19 Released](https://tecadmin.net/postgresql-19-released/)
