# Rust vs Go for a command-line tool

**Summary:** Both languages produce fast-starting, single-binary CLIs, and for most tools (file handling, API clients, text processing) either works. Go is better when you want fast iteration, an easy learning curve and network concurrency. Rust is better when raw performance, memory use or fine-grained control matter. The sources I read are opinion and practitioner pieces, not rigorous benchmarks.

**Shared ground** [1]
- Both compile to a single static binary, so you can just copy it to the target machine with no runtime to install.
- Both start fast, unlike JVM, Python or Node tools.
- Both make errors explicit: Go with `(value, error)` returns, Rust with `Result` and `?`.
- Both have mature CLI libraries. Go has cobra (used by kubectl and the GitHub CLI). Rust has clap, with derive macros, shell completions and good help output.

**Where Go wins**
- **Compile speed:** One source estimates 5–10 s for a medium Go CLI against 30–90 s for a clean Rust build, and several minutes for large Rust projects [1]. Another puts the CI difference at about 10 s vs 60 s per build [2]. Note that the CI-cost figures come from a comparison site and are rough.
- **Learning curve:** Go is small, and C-family developers can be productive within a week. Rust's borrow checker typically takes weeks to months to internalise [1].
- **Concurrency and API work:** Goroutines are simple to use for concurrent network tasks [1][2].
- **Ecosystem fit:** Go suits extending DevOps tooling such as kubectl plugins, Terraform and Helm [2][3].

**Where Rust wins**
- **CPU-bound work:** For large files, heavy text transformation or compression, Rust is reported to be 2–5x faster. The example given is 0.8 s vs 3 s on a million-line log [1].
- **Memory footprint and control:** Rust has no garbage collector. It suits performance-visible tools such as ripgrep, fd, bat and hyperfine [2][3].
- **Error handling:** `?` is more concise than Go's `if err != nil` blocks. Whether that is better is a matter of taste [1].
- **Safety:** The compiler enforces memory safety and prevents data races [3].

**Uncertain or conflicting evidence**
- **Binary size:** Blog posts disagree. Search snippets claim Rust binaries are smaller, such as 8.5 MB vs 14.2 MB in one port and 0.3 MB vs 2.4 MB in another. I did not open these pages, so treat the figures as unverified. Binary size depends heavily on build flags and dependencies.
- **Startup time:** One snippet says Go starts 3.2x faster, while another says both start in about 1–5 ms. I did not verify either. For a CLI the difference is likely negligible.
- **Popularity:** In the 2025 Stack Overflow survey, 16.4% of respondents used Go and 14.8% used Rust [3]. Neither is dominant.

**Rule of thumb:** Choose Go for team projects, API or cloud tools and quick delivery. Choose Rust for performance-critical or data-heavy tools, or when your team already knows Rust.

## Sources

1. [Rust vs Go for CLI Tools: The Honest Comparison (unixy.io)](https://unixy.io/blog/rust-vs-go-cli-tools/)
2. [Rust vs Go for CLI Tools: It Depends (rustvsgo.com)](https://rustvsgo.com/use-case/cli-tools/)
3. [Rust vs Go (JetBrains blog)](https://blog.jetbrains.com/rust/2025/06/12/rust-vs-go/)
