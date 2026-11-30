# REUSE.md

Pieces another team could lift as-is. Feeds the "What I'd reuse" section of each write-up and the shared asset library.

Format: `- <path> · what it does · how to reuse it`

## Week 1
- `src/orchestrator.ts` · runs `claude -p` locked down to an allow list of browser actions, with step, cost and time limits · pass a prompt, system text and zod schema
- `src/prover.ts` (`unsafeReason`) · refuses model-written Playwright tests that reach outside the browser, by walking the syntax tree · call before writing the file; not a sandbox
- `tests/repro/spec.sb` + `sandboxed()` in `src/prover.ts` · macOS sandbox for model-written Playwright tests, localhost only · pass your repo, output and browser folders
- `src/prover.ts` (`classify`) · a claim counts only if its test fails every run on an assertion · works for any Playwright test
- `src/app.ts` (`withApp`) · starts an app, waits for it, always kills its process group · give it a start command and URL
- `src/raw-loop.ts` · the agent loop in about 40 lines, no framework · pass a model function and a map of tools
- `scripts/eval-week1.ts` · scores a found bug by running its test with each planted bug alone · needs flag-controlled bugs; no model or keyword matching
- `scripts/fresh-check.ts` · clones the committed repo (or `--ref <tag>`) to a temp folder, runs the README's `## Setup` shell block verbatim, then check and test · copy as is; it reads setup from your README so the two cannot drift

## Week 2
- `tests/fixtures/fake-claude/claude` · a stand-in for `claude -p` driven by a JSON plan (tool calls, cost, structured output, error reply, crash with stderr); put its folder first on PATH to test a whole hunt offline · copy as is
- `tests/sandbox.test.ts` · proves the macOS sandbox profile lets a spec reach the app's port and refuses a second local port · change the port and profile path

## Week 3
