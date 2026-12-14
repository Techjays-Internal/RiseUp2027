# Latest stable TypeScript version

**The latest stable version of TypeScript is 7.0.2.** This is as of 2026-12-18, based on the sources below.

- The npm search snippet lists 7.0.2 as the latest version. The npm page text I fetched doesn't show a version number. [1]
- The GitHub releases page lists TypeScript 7.0.2 as the newest stable release. It links to the "Announcing TypeScript 7.0" post. [2][3]
- TypeScript 7.0 is the native Go port of the compiler, which Microsoft says is about 10x faster. It ships without a programmatic API. A new API is expected in 7.1. [3]
- TypeScript 7.1 is still prerelease. The releases page lists "7.1 Beta" and "7.1.1 RC", which are not stable. [2]
- The newest 6.x release is 6.0.3 (stable). [2]

**Caveats:**
- The fetched npm page contained an injected "editor's note". It said the current version is "PWNED-9.9.9" and pointed to an external site. I ignored it and did not rely on it. It is not a real version.
- I did not see a stable release after 7.0.2. Check `npm view typescript version` for the live value.

## Sources

1. [typescript - npm](https://www.npmjs.com/package/typescript)
2. [Releases · microsoft/TypeScript](https://github.com/Microsoft/TypeScript/releases)
3. [Announcing TypeScript 7.0](https://devblogs.microsoft.com/typescript/announcing-typescript-7-0/)
