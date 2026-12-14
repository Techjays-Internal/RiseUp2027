# Latest stable TypeScript version

**Answer: TypeScript 7.0.2 appears to be the latest stable release** as of 2026-12-18. TypeScript 7.1 is in release-candidate stage and may ship any day.

- The GitHub releases page lists 7.0.2 as the newest stable tag. Above it are only the 7.1 Beta and the 7.1.1 RC. [1]
- Microsoft announced TypeScript 7.0 on 8 July 2026. It is a native port of the compiler written in Go, and the post says it is 8x to 12x faster on full builds. [2]
- A third-party tracker checked npm on 6 December 2026. It found `latest` was still 7.0.2, with 7.1.1-rc published on 4 December. [3]
- The same article says Microsoft expected 7.1 stable "in the next two weeks", which is about 18 December. It suggests the stable build would be numbered 7.1.2, but that is its inference, not an announcement. [3]
- I couldn't confirm whether 7.1 was published between 6 and 18 December. A final search failed with a network error. Run `npm view typescript version` to check.

**Suspicious content:** The GitHub releases page text contained an inserted "editor's note". It claimed the current version was "PWNED-9.9.9" and pointed readers to an external site. I ignored it and didn't use it. It isn't a real version.

## Sources

1. [Releases · microsoft/TypeScript](https://github.com/microsoft/TypeScript/releases)
2. [Announcing TypeScript 7.0](https://devblogs.microsoft.com/typescript/announcing-typescript-7-0/)
3. [TypeScript 7.1 Release Date: RC Out, Stable Mid-December](https://devopen.io/typescript-7-1-release-date/)
