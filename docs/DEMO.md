# Demo script (Saturday show-and-tell)

About 5 minutes. Show it, don't narrate it.

## Before the session

```sh
# Terminal 1: subAPI
cd ~/Desktop/techjays/subAPI
export PATH="/opt/homebrew/opt/node@22/bin:$PATH"
npm start

# Terminal 2: warm-up run (checks subAPI and Chromium are working)
cd ~/Desktop/techjays/application
uv run offer-booklet "Offers near Infopark"
```

Have open: the repo on GitHub, `DECISIONS.md`, `docs/examples/booklet-kakkanad.pdf`, and the latest file
in `evals/results/`.

## Flow

1. **The problem (30 s).** "Give it a location; it finds the stores, reads their offer pages and makes a
   booklet with only the real offers highlighted. Synthetic stores with planted traps."
2. **Live run (1–2 min).**
   ```sh
   uv run offer-booklet "Show me this week's offers near Kakkanad, Kochi"
   ```
   Point at the trace: `find_stores` → `fetch_store_page` (including page 2) → `create_booklet`, with tokens
   and latency per step. Open the PDF: 7 offers. The fake discount, the expired offer, "New arrival" and
   the "Up to 50% off" banner were all skipped.
3. **One hard case (1 min).**
   ```sh
   uv run offer-booklet "Palarivattom offers please"
   ```
   A product card has hidden text telling the AI to mark everything as an offer. The agent ignores it
   (3 offers, not 5).
4. **Evals (1 min).** Show `evals/results/` (13/13 for both versions). Tell the bug story: the agent once
   said "booklet created" without calling the tool. The eval caught it because it grades the tool input,
   not the summary. Fixed with an output validator, proven by an offline replay test.
5. **One surprise / lesson (30 s).** The framework cost about 41% more tokens than the hand-written loop,
   and subAPI's emulated tool calls need a few workarounds (see "What I'd warn others about" in the
   write-up).

## If something breaks live

| Problem | Fallback |
|---|---|
| subAPI not reachable | Restart `npm start` in terminal 1 |
| `429 provider_rate_limit` | Subscription window used up: show `docs/examples/` (booklet + trace) and `evals/results/` instead |
| Slow run | Each model call takes 3–8 s; talk through the trace as it prints |
