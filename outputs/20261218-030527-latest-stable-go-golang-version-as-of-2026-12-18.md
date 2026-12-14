# Latest stable Go (golang) version as of 2026-12-18

**Answer: Go 1.27.5** is the latest stable release. It was released on 2026-12-08 [2][3].

**Key findings**
- The official Go download page lists **go1.27.5** under "Stable versions," with go1.26.12 listed below it as the previous branch [1].
- The official Release History lists **go1.27.5 (released 2026-12-08)** as the most recent minor revision of the Go 1.27 major release, which came out 2026-08-19 [2].
- The official golang/go GitHub repository shows **go1.27.5** as the newest tag on the release-branch.go1.27 line. The only newer tag is **go1.28rc1**, a release candidate, not a stable release [3].
- Go 1.26.12 (also released 2026-12-08) is the latest patch on the older supported 1.26 line [1][2].

**Caveats**
- Wikipedia's article is out of date. Its versioning section still refers to "the current Go 1.26 release" [4]. I treat this as stale rather than as a contradiction of the official sources.
- Go 1.28 is in release-candidate form (go1.28rc1) and is not yet stable [3]. The official pages I read did not show a 1.28 stable release.
- The official sources are a point-in-time snapshot. A newer patch could have shipped after these pages were cached. Check https://go.dev/dl/ for the current version.
- My searches for a separate news or announcement page timed out, so the release date rests on the go.dev release history [2].

## Sources

1. [Go Downloads – All releases (go.dev)](https://go.dev/dl/)
2. [Go Release History (go.dev)](https://go.dev/doc/devel/release)
3. [Tags · golang/go (GitHub)](https://github.com/golang/go/tags)
4. [Go (programming language) – Wikipedia](https://en.wikipedia.org/wiki/Go_(programming_language))
