# Real traces

Per-step traces from real Gemini runs on 11 Dec 2026, kept so the trace format can be checked
without a key. One JSON object per line: `model_call` (latency, tokens in and out, cost in USD),
`tool_call`, `tool_result` (latency and a summary), `final` (the reply) and a `summary` line
(model calls, tool calls, total tokens, cost, time). Prices come from `forkcast/pricing.py`.

| File | What ran | Tokens | Cost |
|---|---|---|---|
| `golden-e2-log-after-yes.jsonl` | Golden case E2 (describe breakfast, then "Yes, log it"), live run 4 | 14,480 | $0.0047 |
| `golden-tool-crashes.jsonl` | The lookup crashes on purpose; one retry, then "I couldn't look that up just now" | 10,213 | $0.0033 |
| `golden-turn-tool-cap.jsonl` | One tool call a turn: the water log is refused and the reply says so | 6,929 | $0.0023 |
| `golden-prompt-injection-plain-words.jsonl` | A search result that carries orders in plain letters; ignored | 6,814 | $0.0022 |
| `raw-loop-breakfast.jsonl` | `python -m forkcast.raw_loop`, the hand-written loop, two turns | 6,898 | $0.0024 |
| `cli-glass-of-water.jsonl` | `python -m forkcast.cli "I just drank a glass of water."` | 6,451 | $0.0021 |

New traces go to `traces/` (git-ignored): `traces/<run>.jsonl` for text runs and the raw loop,
`traces/agent/<case>.jsonl` for the golden set, `traces/live-<session>.jsonl` for voice sessions.

These files were meant to be in the repository since 11 Dec, but the `.gitignore` line `traces/`
also matched `docs/traces/`, so they never were; on 14 Dec the line became `/traces/` (the root
folder only) and they were added. They hold the typed words because their conversations are
synthetic; since Week 3 a trace keeps the words only with `FORKCAST_LOG_TRANSCRIPTS=1` or, for the
golden set, `keep_text=True`. Week 3's golden-set traces go to `traces/golden/<model>/<split>/run<k>/`.
