# Rust vs Go for Building a Command-Line Tool

## Summary

Both languages produce native, single-binary CLIs that need no runtime installed, so the choice usually comes down to **distribution details, team skills, and how much you care about peak performance and memory control**. Rust tends to win on binary size and fine-grained control; Go wins on simplicity, build iteration speed, and ease of writing concurrent network-heavy code. The evidence is mostly qualitative. The one hands-on measurement I found is a single author's benchmark, so treat it as indicative only.

## Key findings

**Argument parsing and CLI frameworks**
- Rust: `clap` is a full-featured parser, configurable declaratively (derive) or procedurally (builder). Its stated goals include help generation, colored output, and shell completions, and its docs point to `clap_complete` and `clap_mangen` for completion and man pages [1][2].
- Go: `cobra` provides subcommands, POSIX-style flags (via `pflag`), automatic help, shell completion for bash, zsh, fish, and PowerShell, and man page generation. It is used by Kubernetes, Hugo, GitHub CLI, and Helm [3].
- Takeaway: both have mature frameworks. Cobra bundles completion and man-page generation directly, while clap relies on companion crates for them [2][3].

**Binary size and startup**
- A single-author comparison of the same word-count CLI (Apple M4 Max, Rust 1.88, Go 1.27) found a stripped Rust binary of 0.30 MB versus 1.54 MB for Go, with run times roughly tied (~0.10 s vs ~0.07 s on a 17 MB file) [4]. This is one program on one machine, so it shows direction, not a general rule.
- Both produce native binaries with no interpreter startup cost [5]. clap's docs themselves say that its feature goals "can be at odds with fast build times and low binary size" [2].

**Build time and iteration**
- The same benchmark found clean builds about equal (2.35 s vs 2.25 s), but single-edit rebuilds were much faster in Go (0.07 s vs 2.06 s) [4]. The author presents this as a tradeoff, not a universal result.
- A vendor-style guide claims Go compiles "5-10x faster" than Rust, but gives no measurements or source for that figure [6]. Treat it with caution.

**Static linking and distribution**
- Go's default builds are static-friendly single binaries with minimal ceremony [5].
- Rust can also produce static binaries, but it takes care. Static glibc linking requires passing `--target` explicitly because of a Cargo `RUSTFLAGS` quirk (rust-lang/rust#78210). Dependencies that link dynamically (e.g., OpenSSL, libcurl) can silently break static builds; switching to rustls-based crates is the usual fix [7]. The musl target avoids glibc but, per the same author, has unpredictable performance and missing features compared with glibc [7].

**Concurrency and I/O**
- Go's goroutines and channels map cleanly to I/O-bound tools such as parallel API calls or network work, and its garbage collector removes most manual memory management [5][6].
- Rust gives precise control over allocations and streaming of large inputs, which matters for CPU- or memory-sensitive tools [5]. Its ownership and lifetime model is a steeper learning curve for new contributors [5].

**Real-world examples**
- Rust: ripgrep, fd, bat, starship, hyperfine, zoxide [6].
- Go: kubectl, Terraform, gh CLI, Helm, goreleaser, golangci-lint [6].

## Decision guide

| Factor | Favors Rust | Favors Go |
|---|---|---|
| Smallest binary, heavy cross-compiling to musl/embedded | ✓ | |
| Maximum throughput on large files / tight loops | ✓ | |
| Fast edit-compile loop and simple CI | | ✓ |
| Network/API-heavy concurrent tool | | ✓ |
| Built-in completion and man-page generation | | ✓ (cobra) |
| Extending an existing ecosystem (kubectl plugins, Terraform providers) | | ✓ |
| Team already knows one language | Use whichever they know | Use whichever they know |

## Caveats and conflicting evidence

- Most comparison pages are opinion or vendor/blog content. Only the clap and cobra project pages are primary sources, and they describe their own features rather than comparing languages.
- The binary-size and build-time numbers come from one author's benchmark [4]; results will vary with the program, dependencies, and build flags (e.g., Rust stripping, LTO, Go linker flags).
- The "Go compiles 5-10x faster" figure is unsourced [6].
- One blog recommends building the same tool in both languages and measuring on your own workload [5]. That is the most reliable way to decide for a specific project.

## Sources

[1] clap GitHub: https://github.com/clap-rs/clap
[2] clap docs.rs: https://docs.rs/clap/latest/clap/
[3] cobra GitHub: https://github.com/spf13/cobra
[4] Medium benchmark: https://martin128.medium.com/rust-vs-go-for-a-cli-tool-0-3-mb-vs-2-4-mb-and-the-build-time-surprise-63973093050e
[5] TechBytes guide: https://techbytes.app/posts/go-vs-rust-cli-tools-performance-dx-guide-2026/
[6] rustvsgo.com: https://rustvsgo.com/use-case/cli-tools/
[7] msfjarvis.dev, static Rust binaries: https://msfjarvis.dev/posts/building-static-rust-binaries-for-linux/

## Sources

1. [clap - GitHub (clap-rs/clap)](https://github.com/clap-rs/clap)
2. [clap - Rust docs.rs](https://docs.rs/clap/latest/clap/)
3. [cobra - GitHub (spf13/cobra)](https://github.com/spf13/cobra)
4. [Rust vs Go for a CLI Tool: 0.3 MB vs 2.4 MB (Medium)](https://martin128.medium.com/rust-vs-go-for-a-cli-tool-0-3-mb-vs-2-4-mb-and-the-build-time-surprise-63973093050e)
5. [Go vs Rust CLI Tools: Performance and DX Guide [2026]](https://techbytes.app/posts/go-vs-rust-cli-tools-performance-dx-guide-2026/)
6. [Rust vs Go for CLI Tools: It Depends (rustvsgo.com)](https://rustvsgo.com/use-case/cli-tools/)
7. [Building static Rust binaries for Linux](https://msfjarvis.dev/posts/building-static-rust-binaries-for-linux/)
