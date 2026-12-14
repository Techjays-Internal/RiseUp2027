# Latest stable Go version

**The latest stable version of Go is go1.27.5, released 2026-12-08.** Three sites agree on this.

- The official download page lists go1.27.5 first under "Stable versions" [1]. The official release history gives the same version and date. Go 1.27.0 came out on 2026-08-19, and 1.27.5 is the latest minor revision. It includes security fixes to encoding/json, mime and net/http [2].
- endoflife.date, an independent tracker, lists 1.27 as supported with latest 1.27.5 (08 Dec 2026). It also lists 1.26.12 as the latest patch of the older supported line [3].
- The golang/go GitHub tags show go1.27.5 on release-branch.go1.27 [4]. They also show a **go1.28rc1** tag. That is a release candidate, not stable, so it doesn't change the answer.

Go 1.26 (latest patch 1.26.12) is still supported. Go 1.25 and earlier are end-of-life [2][3].

## Sources

1. [Go – All releases](https://go.dev/dl/)
2. [Go – Release History](https://go.dev/doc/devel/release)
3. [endoflife.date – Go](https://endoflife.date/go)
4. [Tags · golang/go](https://github.com/golang/go/tags)
