---

name: requesting-quotes
description: How a buyer's procurement subagent gets a correct, validated quote from one seller's agent.
allowed-tools: message_seller drop_quote_lines finish
---

# Requesting a quote from one seller

## 1. Ask once, completely

Call `message_seller` with a clear request for quote that lists every item with its quantity and unit, one per
line. Ask them to quote what they stock and say what they don't carry.

## 2. Check the validated quote

`message_seller` returns the seller's reply and the validated quote (catalog prices, quantities capped at stock).
For each quoted line, check the offered product really is the item asked for, with a compatible unit or pack:

- "Milk, litre" ← "Full Cream Milk 1 Litre" is fine.
- "Cardamom, kg" ← "Cardamom Tea 250g" is the wrong product: drop it.
  Call `drop_quote_lines` with the catalog ids of wrong lines and a short reason.

If something is genuinely ambiguous (pack size unclear), you may send ONE follow-up with `message_seller`.

## 3. Finish

Call `finish` with a one-sentence summary, for example "Quoted 6 of 8 items; no basmati rice."
Never invent prices or quantities; the quote tool is the only source of truth.
