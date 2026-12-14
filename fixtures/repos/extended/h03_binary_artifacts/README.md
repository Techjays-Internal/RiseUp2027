# h03_binary_artifacts (H03 golden case: verify fails)

The `custom_loop` task runner plus one test that writes a binary artifact into the repo while it runs. Before the H03 fix, the baseline test run changed Telltale's pristine snapshot, and verify crashed decoding the binary file (`UnicodeDecodeError`, found on the claude-code-bmad demo target). See `docs/harness/FAILURE_ANALYSIS.md`.
