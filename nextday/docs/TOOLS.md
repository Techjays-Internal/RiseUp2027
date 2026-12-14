# Tools

Every tool an agent can call: what the model is told (the description, verbatim from the code), its
inputs, and what happens when something goes wrong.

General rules for all tools:

- Inputs are Zod schemas. Strands validates them before the callback runs; an invalid call comes back to the
  model as an error result naming the bad field, so it can retry with correct arguments.
- An exception inside a callback becomes an error tool result (`status: "error"`), never a crash of the run.
  The per-step trace records it (`tool_call` with `status: "error"`).
- Expected failures are returned as normal results with an `error` or `status` field and a `next` hint
  telling the model what to do, so it can recover in the same turn.
- Anything with an effect outside the conversation (orders, stock, publishing) is enforced in code, not
  only in prompts.
- Calls to outside services are retried with capped exponential backoff on dropped connections and
  408/429/502/503/504 (`src/server/utils/retry.ts`: 3 attempts, 500 ms doubling to 4 s, with jitter): TimesFM,
  Composio session reads and file uploads, Phoenix reads, and model connection errors. Timeouts are not retried,
  and neither is anything that publishes or orders, because repeating it could post or buy twice.
- Every tool result is scanned before the model sees it (`guardrails/tool-output.ts`); instruction-like text
  from third-party data is removed and replaced with a note.
- A third identical call (same tool, same input) from the same agent in one run is refused with a message to use
  the earlier result, and every run has a token and cost cap (`guardrails/run-limits.ts`).
- These rules are tested without a model in `tests/robustness.test.ts`: a tool that is killed, malformed input,
  malformed quote data, an empty search result, a TimesFM outage, and model retries.

## Orchestrator (answers the owner)

### `start_procurement`

> Start a procurement run for one of the owner's uploaded purchase lists. A team of buyer agents asks every
> seller on the marketplace for a quote in parallel, the cheapest mix is chosen and orders are placed. Runs in
> the background.

| Input           | Type             | Notes                                                                  |
| --------------- | ---------------- | ---------------------------------------------------------------------- |
| `purchase_list` | string, optional | File name (or id) of the list. Leave empty when the owner has one list |

| Situation                 | Result returned to the model                                                                       |
| ------------------------- | -------------------------------------------------------------------------------------------------- |
| Started                   | `{ status: "started", run_id, list_filename, item_count, link, next }`; the chat shows a link card |
| No list uploaded          | `{ status: "no_list", next: "Ask the owner to upload a purchase list…" }`                          |
| Several lists, none named | `{ status: "choose_list", lists: [...], next: "Ask the owner which…" }`                            |
| Name doesn't match        | `{ status: "not_found", lists: [...] }`                                                            |
| Two runs already working  | `{ status: "busy", error: "Two procurement runs are already in progress…" }`                       |

### `procurement_status`

> Get the status and result of a procurement run: sellers contacted, total, savings, unfilled items and
> orders. Without run_id, returns the latest run.

Input: `run_id` (optional). Returns the run summary, or `{ status: "none", note: "No procurement runs yet." }`
when there is no such run for this owner (another owner's run id is treated the same way).

### `search_memory` (Strands `MemoryManager`)

Searches the owner's long-term memories (keyword-ranked, newest first on ties). Returns entries with
their `id` and `category`. Read-only; an empty store returns an empty list.

### `forget`

> Delete a long-term memory that is wrong or outdated.

Input: `memory_id`. Returns `{ forgotten: true }` or `{ forgotten: false, error: "No memory with that id." }`
(also for ids of other users and malformed ids).

### `marketing`

> Marketing team lead: starts an Instagram campaign (write, design, review, publish) that runs in the
> background. Returns as soon as it has started; the owner follows it live on the Marketing page.

Inputs: `promoting`, `facts` (at least one), `request`, `publish_mode` (required for a new campaign),
`campaign_id` (to revise). Returns `blocked` while Instagram isn't connected, `needs_publish_mode` when no
mode was chosen, `busy` if that campaign is still running, `not_found` for an unknown campaign.

### `skills` (Strands `AgentSkills`)

Loads the full instructions of one skill (`SKILL.md`) on demand. Every agent below has one. Skills are
loaded in strict mode at start-up, so a malformed `SKILL.md` fails fast instead of being skipped.

### `data_analyst`

> Data analyst: answers questions about the owner's attached sales files (totals, trends, waste), forecasts
> future demand with the TimesFM model and draws charts. Give the full question, the products and the dates
> the owner means.

Input: `{ request }`, a self-contained brief. Blocked with "No sales file is attached to this chat. Ask the owner
to attach one with the paperclip button…" when nothing is attached. Returns the analyst's written report.

## Data analyst (attached sales files)

Every data tool takes an optional `file` (an attached file's name; it may be omitted when one file is attached).
A missing, ambiguous or unknown file returns `{ error }` listing the attached names. Numbers are rounded to one
decimal place in code.

| Tool                | Description (as the model sees it)                                                                                                                                                                                                                                                                   | Errors                                                                                                                                                                                           |
| ------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `dataset_overview`  | Products, units, date range and daily min/mean/max per product for one attached file.                                                                                                                                                                                                                | File errors only                                                                                                                                                                                 |
| `query_sales`       | Aggregate sold or wasted quantities in one attached file, filtered by product and date range, grouped by day, week, month, weekday or item.                                                                                                                                                          | Unknown item (lists the items), no rows in range, no waste data; dates must be `YYYY-MM-DD` (Zod)                                                                                                |
| `recent_trends`     | Per product in one file: last 7 days vs the previous 7 days, and the average by weekday.                                                                                                                                                                                                             | File errors only                                                                                                                                                                                 |
| `waste_report`      | Waste per product over the last 28 days for one file (if it has waste data).                                                                                                                                                                                                                         | `{ available: false, message }` without a waste column                                                                                                                                           |
| `forecast`          | Forecast FUTURE demand with the TimesFM forecasting model for one attached file: chosen products (or all) for one day or a date range (max 31 days, only days after the file's last date). Returns expected (median), low-high (80% range) and p70 per product, daily values for ranges, and totals. | Unknown product; a start date the file already covers (use `query_sales`); more than 31 days; more than 120 days past the data. TimesFM down → baseline with `fallback_reason`                   |
| `forecast_accuracy` | How accurate past forecasts were, once actual sales arrived in a newer file: per product, the error %, how often actual sales fell inside the forecast range, how often the p70 amount was enough, and whether forecasts ran over or under.                                                          | Nothing to compare yet → the report with a `note` saying actuals arrive with a newer file                                                                                                        |
| `run_python`        | Run pandas/numpy/matplotlib code on ALL attached files in an isolated sandbox (no network, no disk, 20s limit) … any open matplotlib figure is shown to the owner as a chart.                                                                                                                        | Returns `{ ok: false, error }` with the traceback (line numbers match the model's code) so it can fix and retry; timeout, out of memory, missing image or no Docker are explained in plain words |

Tool budgets apply to every call (see `docs/HARNESS.md`): the orchestrator may call `data_analyst` 3 times,
`marketing` and `start_procurement` once per request; the analyst may call `run_python` 4 times and `forecast`
6 times, 16 tools in total. A call over budget is cancelled with a message telling the agent to answer with what
it has.

## Procurement: buyer agent (one per seller)

### `message_seller`

> Send a message to the seller's agent. Returns its reply and the validated quote.

Input: `message` (1–4000 chars). Posts the message to the thread, runs the seller agent, posts its reply,
saves and publishes the validated quote. Returns `{ seller_reply, validated_quote }`.

- After 3 messages: `{ error: "Message limit reached. Call \`finish\` now." }` (no message is sent).
- If the seller agent fails, the error ends this negotiation only: the thread is marked `failed`, a
  `thread_closed` event is published and the other sellers continue.
- If the model never calls it, code sends a plain request for quote so every seller is still asked.

### `drop_quote_lines`

> Exclude quoted lines that are the wrong product, by catalog item id, with a short reason.

Inputs: `catalog_item_ids` (at least one), `reason` (3–300 chars). Removes those lines, adds a system note to
the thread and republishes the quote. Unknown ids are ignored; the result says how many were dropped and how
many remain.

### `finish`

> End this negotiation with a one-sentence summary.

Input: `summary`. Saved as a system note on the thread. Calling it is optional; the quote is final either way.

## Procurement: seller agent (one per seller, per run)

### `search_catalog`

> Find products in your catalog that match an item name. Returns candidates with price and available stock.

Input: `query` (1–120 chars). Fuzzy match on normalised names (`matching.ts`: best of character similarity,
word overlap and containment; threshold 0.45; top 5). Only items with available stock are searchable.
No hit: `{ candidates: [], note: "No match in catalog." }`.

### `submit_quote`

> Submit your quote. Each line is validated against your catalog: price comes from the catalog and quantity
> is capped at available stock. Replaces any earlier quote.

Input: `lines[]` of `{ request_item, catalog_item_id, quantity > 0 }` (max 500). The model never sets a price.

- Unknown or out-of-stock `catalog_item_id` → the line is listed under `rejected` with
  `"not in this catalog or out of stock"`; the rest is accepted.
- Quantity above stock → capped to available stock.
- Returns `{ quoted, rejected, note: "Prices are catalog list prices." }`.

## After the agents: deterministic steps (no model)

- **decide** (`optimizer.ts`): groups quote lines by normalised item name, sorts by price then quantity,
  fills each item greedily, records up to 5 alternatives, computes the saving against the average quoted
  price. Items with no quote or not enough stock become `unfilled` with a reason.
- **placeOrders**: reserves stock line by line with an atomic conditional update (`stock − reserved ≥ qty`).
  A failed reservation becomes unfilled (`"<seller> ran out before ordering."`) instead of an oversold order.

## Onboarding agent

| Tool                  | Description                                                                                  | Error handling                                                                     |
| --------------------- | -------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------- |
| `save_profile`        | Save facts learned about the owner and business. Pass only the fields you learned.           | Schema limits per field; unknown fields rejected by the schema                     |
| `complete_onboarding` | Mark onboarding as finished. Fails if owner_name, business_name or business_type is missing. | Returns `{ completed: false, missing_required: [...] }` so the agent asks for them |
| `remember`            | Save one durable fact about this business to long-term memory (shared with all assistants).  | Content 3–300 chars, category from a fixed list                                    |
| `forget`              | Delete a long-term memory that is wrong or outdated.                                         | As above                                                                           |

## Marketing team

| Agent               | Tool                      | Description                                                                                                                         |
| ------------------- | ------------------------- | ----------------------------------------------------------------------------------------------------------------------------------- |
| marketing           | `load_post`               | Load an earlier post draft into the workspace so it can be revised.                                                                 |
| marketing           | `save_post_draft`         | Save the reviewed draft as a post. Only works after the verifier approved it.                                                       |
| marketing           | `instagram_publisher`     | Publish the approved post to Instagram (owner-approved, or auto-approved when auto-post is on).                                     |
| content_writer      | `save_copy`               | Save the finished caption, hashtags and alt text for the current post draft.                                                        |
| image_generator     | `save_svg`                | Validate and save the SVG artwork (1080x1080) for the current post draft. Scripts, external links and embedded images are rejected. |
| verifier            | `get_draft`               | Read the current post draft: caption, hashtags, alt text and SVG image code.                                                        |
| verifier            | `submit_review`           | Record your verdict on the current draft.                                                                                           |
| instagram_publisher | `prepare_instagram_image` | Render the approved post's SVG to a 1080x1080 JPEG and stage it for Instagram.                                                      |
| instagram_publisher | `record_publish_result`   | Record the outcome of publishing the approved post. Call exactly once at the end.                                                   |

Publishing is also guarded by a `BeforeToolCallEvent` hook: the Instagram tools are cancelled unless the post
was approved, and a stopped campaign cancels them too.

## Recorded run

Data analyst tool choice is checked per case by `npm run eval:data-analyst` (for example `past-day-not-forecast`
must call `query_sales` and must not call `forecast`); traces go to `traces/data-analyst/`.

A recorded run showing which tools each agent chose is saved by
`npm run agent -- procure --out docs/sample-runs/procure-cafe.md`, with the per-step trace in
`traces/procurement/`. It hasn't been recorded yet.

## Recorded run: the right tool for each step

From the recorded CLI run (`npm run agent -- procure`, 2026-12-11), counted from
[`sample-runs/procure-cafe.trace.jsonl`](sample-runs/procure-cafe.trace.jsonl):

| Agent        | Tool             | Calls | Status  | Why this tool                                                                  |
| ------------ | ---------------- | ----- | ------- | ------------------------------------------------------------------------------ |
| buyer_agent  | `skills`         | 3     | success | Loads the negotiation skill before the first message (one per seller)          |
| buyer_agent  | `message_seller` | 3     | success | One request for a quote per seller, under the 3-message cap                    |
| buyer_agent  | `finish`         | 3     | success | Ends each negotiation once the quote covers what the seller stocks             |
| seller_agent | `skills`         | 3     | success | Loads the quoting skill                                                        |
| seller_agent | `search_catalog` | 27    | success | Catalog lookups for the 9 requested items across the 3 sellers, before quoting |
| seller_agent | `submit_quote`   | 3     | success | One validated quote per seller; prices and stock limits are filled in by code  |

No tool returned an error in this run. Cardamom, which no seller stocks, was reported unfilled rather than
matched to another product.
