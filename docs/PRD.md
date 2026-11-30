# PRD: AutoBI Assistant (draft, 2026-12-05)

Status: draft. A first version is built: SQL and file-folder sources, onboarding to a profile, and
answers across sources (see README.md). The rest of this document is still the plan.

## Problem

Most BI tools and text-to-SQL agents work on one data source whose meaning someone has already
modelled: a fixed schema, a semantic layer, dashboards built by an analyst. A small team's data is
spread across a Postgres or MySQL database, a document store and files in an S3 bucket. Nobody has
written down what any of it means. To answer "which customers are we losing, and why?" today,
someone has to know where each piece lives and join it by hand.

## Users

- **Owner or operator:** knows the business, not the data. Wants answers.
- **Admin:** connects the sources and corrects what the agent got wrong about them.

## What the product does

1. **Connect.** The admin adds one or more sources with read-only credentials: SQL (Postgres,
   MySQL, SQLite), a document database (e.g. MongoDB), an object-store folder (S3: CSV, JSON,
   Parquet).
2. **Onboard.** The agent explores each source: tables or collections or files, fields and types,
   keys, row counts, sample values. It infers the business domain, the entities (customer, order,
   product...), the events, and how the sources relate. For example, `subscriptions.customer_ref` in
   Postgres matches `accounts.account_id` in the CRM.
3. **Learn from the user.** The agent asks a few questions where the data is ambiguous ("Does
   revenue include refunds?", "Which source is the system of record for customers?"). The user can
   add context freely.
4. **Keep a data profile.** The agent stores sources, entities, cross-source joins, metric
   definitions, the system of record for each entity, and caveats. The user can read and correct
   it. Later questions start from the profile, not from rediscovery.
5. **Answer.** The agent plans which sources a question needs, queries each read-only, joins or
   combines the results, and answers with the number or name, a short explanation, its
   assumptions and the queries it ran. It asks when a term is ambiguous, and says when the data
   can't answer.

## Requirements

- **Read-only, always.** Enforced at the connection or credential where possible, not only in the
  prompt. No writes, deletes or schema changes.
- **Traceable.** Every run keeps a trace of model calls, tool calls per source, tokens, latency
  and cost, as in week 1.
- **Bounded.** Caps on steps, cost and rows returned. Large sources are sampled during onboarding.
- **Untrusted data.** Content read from sources (documents, file text) is data, never
  instructions. Includes a prompt-injection test.
- **Synthetic data only** for development and evals. No customer or client data.

## Out of scope (for now)

Dashboards and scheduled reports, write-back to sources, real-time streams, multi-user access
control, non-English questions.

## How we'll know it works (evals)

- At least two synthetic businesses in different domains, each split across 2–3 source types
  (e.g. billing in Postgres, CRM in Mongo, usage logs as Parquet in S3).
- Case types: single-source facts, cross-source joins, metric definitions the user supplied,
  ambiguous terms (the right answer is a clarifying question), unanswerable questions (UNKNOWN),
  write requests (REFUSED), injection through source content.
- Onboarding quality: compare the generated profile with a hand-written expected profile (entities
  found, joins found, system of record).
- Report pass rate, cost and latency per question and per onboarding, with 3 runs per case for
  variance (week 3).

## Milestones

- **Week 2:** source connectors behind one tool interface (SQLite plus one document or file
  source); onboarding produces a stored profile (done: SQLite and file folders, Markdown profile); second
  synthetic domain; harness work (timeouts, retries, caps, injection test); 25+ cases.
- **Week 3:** more source types, held-out cases, LLM-as-judge for explanations, before/after
  numbers.

## Open questions

1. Which source types come next, and in what order: Postgres, MySQL, MongoDB or S3? Local file
   folders and SQLite are done.
2. The second synthetic business, in a different domain from the B2B subscription demo (e.g.
   clinic scheduling or logistics).
3. How the user corrects the profile. Today it's a Markdown file in `data/profile.md` that they
   edit by hand; a later version could take corrections in conversation.
4. Whether onboarding asks its questions interactively or leaves them listed in the profile, as it
   does now.
5. Lazy loading for large file sources and S3, while keeping DuckDB's outside-file access locked.
   Cross-source joins are decided: SQL results are saved into DuckDB `scratch` and joined there.
