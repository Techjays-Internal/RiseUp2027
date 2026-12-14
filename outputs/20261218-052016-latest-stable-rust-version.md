# Latest stable Rust version

**Short answer (unverified):** a search snippet from releases.rs lists the stable Rust version as **1.100.1**. The same snippet lists beta as 1.101.0, due 24 December 2026, and nightly as 1.102.0. I could not open that page or any other source, so I can't confirm this.

**Evidence status:** Every fetch_page call failed with a connection error. The failed pages were doc.rust-lang.org/stable/releases.html, releases.rs and blog.rust-lang.org. I read no pages, so I have no cited sources. The snippet is the only evidence, and it comes from a single site.

A snippet from the official Rust release notes page mentions "version 1.94 up to 1.100". That fits 1.100 being a recent release, but it doesn't settle which version is current.

**To confirm:** run `rustc --version` after `rustup update stable`. You can also check blog.rust-lang.org/releases/ or the official release notes.

## Sources

_No reliable sources were found._
