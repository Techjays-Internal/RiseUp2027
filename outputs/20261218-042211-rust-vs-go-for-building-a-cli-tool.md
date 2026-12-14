# Rust vs Go for building a CLI tool

## Summary
Both are strong choices. Each produces a single, dependency-free native binary, and each has a mature argument-parsing library (Go's cobra, Rust's clap). For most CLIs, such as API clients, sysadmin tools and file manipulation, the language is not the bottleneck. Choose **Go** for fast iteration, an easier learning curve and network-heavy tools. Choose **Rust** for CPU-heavy work, small binaries or memory efficiency, and when the extra upfront learning cost is acceptable.

## Where they agree
- Both compile to a single static binary that you can copy to a target machine, with no runtime to install. Both start fast, and the sources describe startup as negligible for either language [1][3].
- Both have good CLI libraries. Go has cobra (used by kubectl and the GitHub CLI) and Rust has clap with derive macros. Both generate shell completions and help output [1].
- Both make errors explicit, with Go's `(value, error)` returns and Rust's `Result` [1].

## Differences
| Factor | Go | Rust |
|---|---|---|
| Compile speed | A medium CLI builds in about 5–10 s [1] | A clean build takes 30–90 s, and up to several minutes with heavy dependencies [1] |
| Learning curve | Small language, productive within about a week [1] | The borrow checker takes weeks to months to learn [1] |
| CPU-bound performance | Fast enough for most work | Often 2–5x faster on heavy parsing, compression or large-file processing [1] |
| Binary size (small program) | About 5–15 MB out of the box [3] | About 2–8 MB with LTO and strip, and smaller with more tuning [3] |
| Standard library | Large, so a tool can have zero external dependencies [3] | Smaller, so a typical tool pulls in 5–20 crates [3] |
| Cross-compilation | `GOOS=… GOARCH=… go build` just works [3] | Excellent, but you must install the target toolchain [3] |
| Safety | Garbage collector and runtime panics | Memory safety and data-race freedom enforced at compile time, with no GC pauses [2][3] |
| Error ergonomics | Verbose `if err != nil` | Concise `?` operator, but it needs type-system knowledge [1][3] |

## Rule of thumb
- Go suits API-driven or network-bound tools, rapid prototyping, teams new to systems languages, and simple distribution [3].
- Rust suits parsing- or compute-heavy tools, memory-constrained environments, security-sensitive tools, and cases where predictable latency matters [3].

## Caveats
- The sources are mostly opinion pieces from practitioners, not rigorous benchmarks. The JetBrains page is a general vendor overview, not CLI-specific [2].
- The sources do not agree on every number. Search snippets I did not open claimed Go binaries are about 3.6 MB at the median, and one article claimed 0.3 MB for Rust against 2.4 MB for Go. Both are far smaller than the 5–15 MB Go figure above. Binary size depends heavily on build flags, so measure your own tool.
- Rust's size and speed advantages are real but rarely decisive for typical CLIs [1][3].

## Sources

1. [Rust vs Go for CLI Tools: The Honest Comparison — unixy.io](https://unixy.io/blog/rust-vs-go-cli-tools/)
2. [Rust vs Go: Which Language Should You Choose in 2026? (JetBrains)](https://blog.jetbrains.com/rust/2025/06/12/rust-vs-go/)
3. [Rust vs Go for CLI Tools: A Practical Comparison — besterry.com](https://besterry.com/posts/rust-vs-go-for-cli-tools/)
