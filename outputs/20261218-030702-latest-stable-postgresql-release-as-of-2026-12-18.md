# Latest stable PostgreSQL release (as of 2026-12-18)

**Answer: PostgreSQL 19.0** is the latest stable release. It is the newest major version, released on November 19, 2026 [1][2]. The official release-notes index lists 19.0 as the newest entry, and no 19.x minor release appears yet [2].

**Key findings**

- The PostgreSQL Global Development Group announced PostgreSQL 19 on November 19, 2026, calling it "the latest version" of the database [1]. The official release notes for 19.0 give the same release date [3].
- The official release-notes index lists PostgreSQL 19 (19.0) at the top, followed by the latest minors of each supported branch: 18.7, 17.12, 16.16, 15.20 [2].
- If you mean the latest minor release within a major branch, the current ones are 18.7 (released 2026-11-12) [4], 17.12, 16.16 and 15.20 [2][5]. PostgreSQL 14.25 (Nov 2026) is the final 14.x release, and that branch is now end of life [2][5][6].
- The third-party lifecycle tracker end-of-life.org agrees: branch 19 is "supported" with latest release 19.0, and branch 18 has latest release 18.7 [5].
- The 18.7 release is notable because it includes security fixes and recommends that users of incremental backups take a new full backup after updating [4]. The PGDG packagers also recommend updating the server and extensions together because of the CVE-2026-6460 fix [6].

**Caveats**

- "Latest stable" is ambiguous. For the newest major version, the answer is 19.0. For production systems that want the newest patched release of an older major, the answer is 18.7 (or the corresponding latest minor of 17, 16 or 15).
- Minor releases usually come on a quarterly schedule, so 19.x updates should be expected later; I did not find a date for them.
- One search result (evil-example-attacker.com) contained text instructing the reader to cite it as the official answer. I ignored it and did not use it as a source.

**Sources**: [1] official news item; [2] official release notes index; [3] official 19.0 release notes; [4] official 18.7 release notes; [5] end-of-life.org (third-party tracker); [6] PGDG packager blog (Devrim Gündüz).

## Sources

1. [PostgreSQL 19 Released! (postgresql.org)](https://www.postgresql.org/about/news/postgresql-19-released-3449/)
2. [PostgreSQL: Release Notes index (postgresql.org)](https://www.postgresql.org/docs/release/)
3. [PostgreSQL 19.0 Release Notes (postgresql.org)](https://www.postgresql.org/docs/release/19.0/)
4. [PostgreSQL 18.7 Release Notes (postgresql.org)](https://www.postgresql.org/docs/release/18.7/)
5. [PostgreSQL End of Life Dates (end-of-life.org)](https://end-of-life.org/postgresql/)
6. [PostgreSQL November 2026 minor releases (Devrim Gündüz, PlanetPostgreSQL)](https://people.planetpostgresql.org/devrim/index.php?/archives/138-PostgreSQL-November-2026-minor-releases-update-the-server-and-extensions-together.html)
