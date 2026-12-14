# Rust vs Go for building a CLI tool

**Summary:** Both are excellent for CLIs. Each produces a single binary with no runtime to install, and each has a mature argument-parsing library. The deciding factors are usually iteration speed and team familiarity (favoring Go) versus raw performance, memory safety and small binaries (favoring Rust) [1][2][3]. The sources are blog and opinion pieces with no rigorous benchmarks, so the figures below are rough.

| Aspect | Go | Rust |
|---|---|---|
| Compile speed | Medium CLI builds in about 5–10 s [1] | Clean builds about 30–90 s, and up to minutes with heavy async or crypto dependencies [1] |
| Learning curve | Small language, productive within a week or so [1] | Borrow checker takes weeks to months to internalize [1] |
| Runtime performance | Fast enough for most work, especially I/O-bound tools [1][3] | Often 2–5x faster on CPU-bound work, with no GC pauses [1][3] |
| Startup time | About 1–5 ms for a trivial program [3] | About 1–5 ms for a trivial program [3] |
| Binary size | About 5–15 MB for a small program [3] | About 2–8 MB with LTO and strip, and smaller with more tuning [3] |
| Dependencies | The standard library covers HTTP, JSON and crypto [3] | Smaller standard library. A typical networked CLI pulls in about 5–20 crates [3] |
| Cross-compilation | Simplest: `GOOS=... go build` [3] | Good, but you must install the target toolchain [3] |
| Error handling | Explicit `if err != nil`, which is verbose but readable [1][3] | `Result` and `?`, which is concise and compiler-enforced [1][3] |
| Memory safety | Garbage collection plus runtime panics | Compile-time prevention of use-after-free and data races [3] |
| CLI library | cobra, used by kubectl and gh [1] | clap with derive macros [1] |

**Choose Go if:**
- The tool is API-driven or does concurrent network work (goroutines suit this).
- A team is working on it and CI speed matters.
- You want to extend an existing Go ecosystem such as kubectl plugins or Terraform. Examples are kubectl, terraform, gh and helm [2].

**Choose Rust if:**
- Performance is visible to users, as with search, linting or processing large files.
- Memory footprint, predictable latency or security matter.
- You are targeting musl or embedded Linux.
- Examples are ripgrep, fd, bat and hyperfine [2].

**Caveats:**
- Some search results claim large binary-size and speed wins for Rust over Go (for example 40–62% smaller binaries). I did not read them, so I don't rely on them.
- Compile-time cost figures, such as CI cost per engineer, come from one advocacy-style page [2].
- Binary-size ranges vary with build flags, and UPX compression is not always acceptable.
- One author notes that "performance" is rarely the real deciding factor for a CLI [3].

## Sources

1. [Rust vs Go for CLI Tools: The Honest Comparison (unixy.io)](https://unixy.io/blog/rust-vs-go-cli-tools/)
2. [Rust vs Go for CLI Tools: It Depends (rustvsgo.com)](https://rustvsgo.com/use-case/cli-tools/)
3. [Rust vs Go for CLI Tools: A Practical Comparison (besterry.com)](https://besterry.com/posts/rust-vs-go-for-cli-tools/)
