# Rust vs Go for building a CLI tool

**Summary:** Both are good choices. Each compiles to a single native binary, has a mature argument-parsing library, and starts fast. Go is usually the better fit when iteration speed, team onboarding and network or API work matter most. Rust is usually the better fit when CPU-heavy work, memory use, binary size or maximum robustness matter most. The sources below are mostly blog and opinion pieces, not rigorous benchmarks. The numbers are rough and vary by project.

| Factor | Go | Rust |
|---|---|---|
| Compile speed | A medium CLI builds in about 5–10 s [1] | A clean build takes about 30–90 s, and 2–5 min with heavy async or crypto dependencies [1] |
| Learning curve | Small language. Productive within about a week [1] | The borrow checker takes weeks to months to internalize [1] |
| CLI library | cobra (used by kubectl and gh) [1][2] | clap, with derive macros [1] |
| Runtime performance | Fast enough for most tools. I/O-bound work is dominated by the network or disk [1][3] | Often 2–5x faster on CPU-bound work such as large files, parsing and compression. There is no GC [1][3] |
| Binary size | About 5–15 MB for a small program [3] | About 2–8 MB with LTO and strip [3] |
| Dependencies | The standard library covers HTTP, JSON and more, so a CLI can have zero external dependencies [3] | The standard library is smaller. A typical API-calling CLI pulls in 5–20 crates [3] |
| Error handling | Explicit `if err != nil`. Verbose but readable [1] | `Result` and `?`, which is concise. Often paired with anyhow or thiserror [1][3] |
| Cross-compilation | Very easy (`GOOS`/`GOARCH`) [3] | Good, but you must install the target toolchains [3] |
| Safety | GC plus runtime panics [3] | Memory and data-race safety checked at compile time [3] |
| Concurrency | Goroutines and channels are simple [1][2] | Powerful, but harder to learn [1] |

**Examples in the wild:**
- Rust: ripgrep, fd, bat, starship and hyperfine [2].
- Go: kubectl, terraform, gh, helm and goreleaser [2].

**Rough guidance:**
- **Choose Go** if you are building a team project with fast CI, an API client, or a tool that extends an existing Go ecosystem. Also choose it if rapid prototyping matters [2][3].
- **Choose Rust** if you are building a search, lint or parse tool that handles large inputs, or if memory footprint or a tiny binary matters. Also choose it if you want compile-time guarantees and can accept the learning cost [2][3].
- **Don't decide on startup time.** Both start in milliseconds, so it is not a differentiator [1][3].

**Caveats:**
- The sources are opinion-based, and the figures are anecdotal estimates.
- The cost estimate on rustvsgo.com (CI minutes) is illustrative [2].
- Some search results claimed dramatic gains from migrating from cobra to clap. I did not read them, so I haven't relied on them.
- I did not independently benchmark either language.

## Sources

1. [Rust vs Go for CLI Tools: The Honest Comparison — unixy.io](https://unixy.io/blog/rust-vs-go-cli-tools/)
2. [Rust vs Go for CLI Tools: It Depends. Here's How to Pick.](https://rustvsgo.com/use-case/cli-tools/)
3. [Rust vs Go for CLI Tools: A Practical Comparison - besterry.com](https://besterry.com/posts/rust-vs-go-for-cli-tools/)
