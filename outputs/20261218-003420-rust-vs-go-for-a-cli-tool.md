# Rust vs Go for a CLI tool

**Summary:** Both are good choices. Each compiles to a single static binary with mature argument-parsing libraries, and the differences are mostly in trade-offs. Go gives faster iteration and a gentler learning curve. Rust gives better raw performance, smaller binaries and stronger compile-time safety. The sources are opinion and comparison articles, not rigorous benchmarks, so treat the numbers as rough.

**Where they agree** [1]
- Both produce single static binaries that you can copy to a machine and run, with no runtime to install.
- Both start fast and make errors explicit: Go uses `(value, error)` returns and Rust uses `Result`.
- Both have excellent CLI libraries. Go has cobra, which powers kubectl and the GitHub CLI. Rust has clap with derive macros. Both generate help text and shell completions [1].

**Go advantages**
- **Compile speed.** One source estimates 5–10 s for a medium Go CLI versus 30–90 s for a clean Rust build, and minutes for large Rust projects [1]. Another source says Go compiles 5–10x faster [2].
- **Learning curve.** Go is productive within about a week. Rust's borrow checker typically takes weeks to months to internalize [1][3].
- **Concurrency.** Goroutines and channels are simple, which suits concurrent network or API work [1][2].
- **Cross-compilation.** Setting `GOOS` and `GOARCH` is enough [3].
- **Ecosystem.** Go dominates Kubernetes and cloud tooling (kubectl, terraform, helm, gh), with first-class SDKs and client libraries [2][3].

**Rust advantages**
- **CPU-bound speed.** One source reports 2–5x faster than Go on heavy file and text processing, with no GC pauses [1][3]. Most CLIs are I/O-bound, so this is rarely decisive [1].
- **Binary size.** Rust typically gives 2–5 MB with musl, versus 10–20 MB for Go [3]. Binary sizes vary by project, and I did not verify these figures independently.
- **Safety.** There are compile-time guarantees against data races and null dereferences. Go can still hit nil panics and races at runtime [3].
- **Error handling.** The `?` operator is more concise than Go's repeated `if err != nil` [1].
- **Examples.** Rust is used for ripgrep, fd, bat and starship [2].

**Caveats**
- Rust cross-compilation is a one-liner for pure-Rust crates. It needs a cross-linker (for example cross-rs) when C dependencies such as OpenSSL or SQLite are involved [3].
- The CI cost figures in [2] are back-of-envelope estimates.
- I did not read the benchmark-style posts that turned up in search (for example johal.in and Medium). They make conflicting claims, such as Go starting faster than Rust. [1] says startup time is similar.

**Recommendation**
- Choose Go for team or internal tools, API or network clients, a Kubernetes-adjacent ecosystem, or when fast iteration matters.
- Choose Rust when performance is user-visible (search, linting, big-data processing), when binary size or memory is tight, or when you want the strongest correctness guarantees and can accept the learning curve.
- If neither constraint applies, pick the language your team already knows [1].

## Sources

1. [Rust vs Go for CLI Tools: The Honest Comparison (unixy.io)](https://unixy.io/blog/rust-vs-go-cli-tools/)
2. [Rust vs Go for CLI Tools: It Depends (rustvsgo.com)](https://rustvsgo.com/use-case/cli-tools/)
3. [Go vs Rust: Feature Comparison (devops-daily.com)](https://devops-daily.com/comparisons/go-vs-rust)
