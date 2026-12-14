# Rust vs Go for building a CLI tool

**Summary:** Both are very good for CLIs. Go is usually better for fast iteration, concurrency and team velocity. Rust is usually better for performance-critical tools, small binaries and strong safety guarantees. All three sources are opinionated comparison blogs or sites, not controlled benchmarks, so the numbers below are indicative only.

**Common ground**
- Both produce single static binaries, start fast, and make errors explicit through `(value, error)` in Go or `Result` in Rust [1].
- Both have mature CLI libraries. Go has cobra, viper and bubbletea. Rust has clap, ratatui and indicatif [1][3].

**Go's advantages**
- **Compile time.** A medium Go CLI builds in about 5–10 s. A clean Rust build takes about 30–90 s, and more for large async or crypto-heavy projects [1]. Another source claims Go compiles 5–10x faster [2].
- **Learning curve.** Go is productive within about a week. Rust's borrow checker takes weeks to months to internalise [1][3].
- **Concurrency.** Goroutines and channels are simple, while async Rust with tokio is more complex [3]. This suits API clients and concurrent network work [2].
- **Ecosystem.** Go dominates Kubernetes and DevOps tooling (kubectl, terraform, gh, helm) and has first-class cloud SDKs [2][3].
- **Cross-compilation.** Setting GOOS and GOARCH is enough. Rust is also easy for pure-Rust crates, but crates with C dependencies need a cross-linker [3].

**Rust's advantages**
- **Speed.** One source claims 2–5x faster on CPU-bound work such as large files, text processing or compression [1]. Another says ripgrep-style tools can beat predecessors by an order of magnitude [3]. For network-bound tools the difference is rarely decisive [1].
- **Binary size.** Typically about 2–5 MB with musl, against about 10–20 MB for Go [3]. These are typical figures from the source, not measured by me.
- **Safety.** Compile-time guarantees against data races and null dereferences, and no GC latency spikes [3].
- **Error handling.** The `?` operator is more concise than `if err != nil`, though one author calls this a matter of taste [1][3].
- **Examples:** ripgrep, fd, bat, starship, hyperfine [2].

**Recommendation**
- Choose Go for internal or DevOps CLIs, API wrappers, team projects and quick prototypes.
- Choose Rust for tools that process large data, tools where binary size or memory matters, or tools where user-visible speed is the product.
- If neither case clearly applies, pick the language your team already knows. One source says "your ability to ship" decides it [1].

**Caveats:** The sources are blog and comparison sites. The figures (2–5x speed, compile times, binary sizes) are unverified approximations and vary with the project.

## Sources

1. [Rust vs Go for CLI Tools: The Honest Comparison](https://unixy.io/blog/rust-vs-go-cli-tools/)
2. [Rust vs Go for CLI Tools: It Depends. Here's How to Pick.](https://rustvsgo.com/use-case/cli-tools/)
3. [Go vs Rust: Feature Comparison, Pros/Cons, and Verdict](https://devops-daily.com/comparisons/go-vs-rust)
