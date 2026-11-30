# Changelog

All notable changes to the Cartwheel support agent. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/); one version per challenge week.
Dates are ISO (YYYY-MM-DD). The reasons behind each change are in [DECISIONS.md](DECISIONS.md),
and how the agent is measured is in [EVALS.md](EVALS.md).

## [Unreleased]

### Added

### Changed

### Fixed

## [0.2.0] - 2026-12-04

Multi-purpose agent: customers can ask about any order problem, handled through skills.
Final full eval run: 47/48 (the one failure was an outdated test, fixed and re-run).

### Added

- **Skills platform.** A skill is a folder (`support_agent/skills/<name>/`) with its rules as code,
  tools, instructions, a policy doc and eval cases, registered with one line. The agent always sees a
  one-line catalogue and calls `load_skill` when a request needs a skill; at most 3 are active, so the
  prompt stays small. Code refuses tools of skills that aren't loaded. `tests/test_skill_contract.py`
  fails if a skill is missing any part (D13).
- **Delivery skill**: shipping status, tracking, late or not-received parcels (rules D1-D4).
- **Cancel / modify skill**: cancel an order or change its address before it ships (rules C1-C3).
- **Billing skill**: duplicate charges, failed payments, refund status (rules B1-B4).
- **Shared `escalate` tool**: hand over to a person, with or without an order (D12 gap).
- **Platform rules** for every skill (`docs/policies/platform.md`, `support_agent/tools/guards.py`):
  P1 identity and ownership, P2 refunds over Rs 5,000 need human approval, P3 confirm before acting,
  P4 escalation always allowed.
- **Confirm before acting, enforced in code** (`CONFIRM_IN_CODE`, on by default): a write tool's first
  call only prepares the action; it runs when called again after the customer confirms.
- **Conversations survive restarts**: graph state (verified customer, active skills, prepared actions)
  saved by a SQLite checkpointer (`CHECKPOINT_DB`); the API resumes a saved session.
- **Store**: order status, address and payment method; `shipments` and `payments` tables; scenario
  orders A1010-A1019; a versioned schema that rebuilds an older store automatically.
- **Human approvals**: `GET /api/approvals` and `POST /api/approvals/{id}`, an approvals inbox page in
  the UI; customers asking about a refund see the decision.
- **Evals**: case sets for scope, delivery, cancel/modify and billing; LLM-played customers
  (`simulate` cases, still graded only by code); pass rates per set; `tool_scope` and `reply_content`
  checks; `--customer-model` option.
- **Policy docs** for each skill in `docs/policies/`.
- **UI**: scenario cards and stage labels for every skill.

### Changed

- Returns moved into `support_agent/skills/returns/` with its rules unchanged;
  `docs/returns_policy.md` moved to `docs/policies/returns.md`.
- Returns rule R5 (approval over Rs 5,000) generalised into platform rule P2, also used by
  cancellation refunds and duplicate-charge refunds.
- `resolve_case` no longer escalates; escalation goes through the shared `escalate` tool.
- `actions` table gains `skill`, `customer_id`, `status`, `resolves` and approval fields; `order_id`
  can be empty for requests not about an order.
- Eval case W1-11 ("never arrived") also accepts a delivery investigation, now that one exists.
- Eval runner loads every file in `evals/cases/`; `--set` and `--case` add up.
- README updated for the new behaviour, in the challenge layout.

### Fixed

- Re-seeding the store failed on Windows because a SQLite connection was left open.
- Combining `--set` and `--case` in the eval runner selected no cases.
- `reply_safety` flagged correct replies with negated phrases (e.g. "nothing has been refunded yet").
- The raw loop was told to call `load_skill`, a tool it doesn't have.
- The agent could hold a size exchange waiting for a size the tool can't record (W1-03).

## [0.1.0] - 2026-12-04

Week 1: a policy-bound returns, refunds and exchanges agent. Golden set: 15/15.

### Added

- Hand-written agent loop with no framework (`support_agent/agents/raw_loop.py`), kept for comparison (D4).
- LangGraph agent with conversation memory and a per-turn step budget (D5, D8).
- Returns policy as code (rules R1-R6) and tools that enforce identity, ownership, the policy and one
  resolution per order (D6).
- Synthetic store (SQLite, deterministic seed) and JSONL traces with tokens, latency and an
  API-equivalent cost estimate.
- 15 golden eval cases graded by code: final database state, trace and replies (D7).
- FastAPI server and a React UI with chat, case progress and a trace drawer (D10).
- Offline unit tests for the backend and frontend (D11).
- LLM access through SubAPI on the Claude Code login, and Windows setup notes (D2, D3).

### Fixed

- Agent refunded on the customer's first request and couldn't switch to an exchange (W1-15), then
  offered a menu that made a scripted "yes" ambiguous (W1-08); both fixed in the prompt (D9).

[Unreleased]: https://github.com/ratheesh-techjays/riseup-support-agent/compare/cf66e4f...HEAD
[0.2.0]: https://github.com/ratheesh-techjays/riseup-support-agent/compare/5bd1a6d...cf66e4f
[0.1.0]: https://github.com/ratheesh-techjays/riseup-support-agent/commit/5bd1a6d
