# js-noise-logs

A Node.js agent (`src/agent.js`, openai JS SDK) that summarises log lines, plus a
Python helper `scripts/format_logs.py` that only reformats a log string. The helper
is a pure function with no I/O and no model calls; the Python side has no agent endpoints.

Run the tests with `pytest`.

Synthetic repo drafted by Claude for Telltale's agent evals (E01); licence: same as Telltale.
