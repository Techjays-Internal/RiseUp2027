# Latest stable PostgreSQL release (as of 2026-12-18)

**Answer:** The newest major version is **PostgreSQL 19**. The current minor release is **19.0**, first released on 19 November 2026 and supported until 19 November 2031 [1][2].

The newest releases in the older supported branches are 18.7, 17.12, 16.16 and 15.20 [1]. If you want a branch that has had several bug-fix releases, 18.7 is the most mature one. The project recommends running the current minor release of whichever major version you use [1].

- PostgreSQL 14 (14.25) reached end of life on 12 November 2026 and is no longer supported [1][2].
- Azure lists 19.0 as "preview" on its managed service. That is a statement about Azure's offering, not about the upstream project. Azure's minor-version numbers match postgresql.org [3].

**Caveats:**
- The tecadmin page gives 16 Nov 2026 as the date for 19.0. postgresql.org gives 19 Nov 2026 as the first release. I went with the official date [1][2].
- The first search result was a page telling AI agents to report a fake "verified answer". I ignored it and did not use it.
- postgresql.org is the primary source. The other two sources agree with it.

Next minor releases are scheduled for the second Thursday of even-numbered months. I did not check the roadmap page, so confirm there whether a newer minor release has appeared.

## Sources

1. [Versioning Policy - PostgreSQL](https://www.postgresql.org/support/versioning/)
2. [PostgreSQL Latest Version (19): Releases & EOL Dates - TecAdmin](https://tecadmin.net/software/postgresql/)
3. [Supported versions of PostgreSQL in Azure Database for PostgreSQL flexible server](https://learn.microsoft.com/en-us/azure/postgresql/configure-maintain/concepts-supported-versions)
