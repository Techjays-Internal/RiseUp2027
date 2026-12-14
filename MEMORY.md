# MEMORY.md

Working memory for this repo: what we know **right now** that the code and git history don't show.
CLAUDE.md is *how* to work here, DECISIONS.md is *why* things are the way they are (by ID), and this
file is *where things stand*. Claude Code loads it every session through CLAUDE.md.

**How to keep it useful**
- Read it at the start of a session; update it at the end (state, open work, new gotchas).
- Under 150 lines. Only facts you can't get from the code or `git log`. Bullets, not prose.
- Date entries (YYYY-MM-DD). Delete what's done or no longer true; don't let it pile up.
- Link DECISIONS by ID instead of re-explaining. No customer names, emails or secrets.
- This is context, not enforcement: hard rules belong in code, tests or hooks.

## Current state (2026-12-04)

- `main` has the multi-purpose agent: PR #1 (`cf66e4f` skills) and PR #2 (`e1a2377` CHANGELOG/EVALS)
  are merged. CLAUDE.md and MEMORY.md are on `feat/multi-purpose-skills` (recreated after the merge),
  waiting for a PR.
- Skills: returns, delivery, cancel_modify, billing. Shared tools: verify_customer, get_order,
  load_skill, escalate. Confirm-before-acting enforced in code (`CONFIRM_IN_CODE=true`).
- Evals: 54 cases in 7 sets (EVALS.md). Unit tests: backend 322, frontend 55, all passing.

- 2026-12-05: repositioned as an "order resolution agent" in the UI, README, API title and CLI (D14).
  Copy only; prompt and behaviour unchanged. Not committed yet.

- 2026-12-05: case-file mode built on `feat/case-file-mode` and made the default (D15). Both modes
  48/48 on one run each; case mode 4.2 model calls per case vs 5.0. Backend tests 254. Not committed.
- 2026-12-05: disputed-claim investigation added (`claims` skill, `get_evidence`, orders A1020-A1025, D16).
  Case mode 53/54 on one full run (W1-14 expectation widened, passed on re-run). Skills mode not re-run.
  Synthetic customers now have US names (emails changed; phone digits unchanged).
- Schema is version 6 (`evidence`, `evidence_views`); `data/store.db` is rebuilt on next start.
- 2026-12-16: reply-quality grader (`evals/judge.py`), 14 hard cases (H set, 68 cases total), hillclimb
  runner (`evals/hillclimb.py`, state in `.claude/hillclimb/reply-quality/`) (D17). Prompt round 1
  reverted (inside noise); code fixes kept: `Option.until` on returns options, P3 message "prepared, not a
  failure". Backend tests 336. Nothing committed yet.

## Open work / next

- Claim orders still offer normal returns options next to claim options (not blocked in code).
- Re-run skills mode with the claims skill; repeat the full case-mode run.

- Repeat the case vs skills eval comparison (one run each so far) before relying on the cost difference.
- Structured confirmation (button + `interrupt`); provider errors still shown raw to the customer.

- Open a PR from `feat/multi-purpose-skills` to `main` for CLAUDE.md and MEMORY.md. Branches are
  deleted after merge on GitHub: `git fetch` first and start new work from an up-to-date `main`.
- Browser check done 2026-12-05 for the chat page with the live agent run panel (one defective-item
  case, two turns, case mode, 1440px wide). Not checked by eye: the approvals page, dark mode, narrow widths.
- `/api/approvals` has no authentication (fine for the local demo, listed in README limitations).
- Reply grader: user spot-checked its fails, not its passes. Prompt changes need more resolution
  (paired noise about ±13 points at 34 held-out cases x 2 reps): more reps on cases that vary, or more cases.
- The hillclimb runner's harness gate must be re-approved by the user (`--approve-harness`) after any
  change to evals/ runner, grader, checks or cases (H-05 phrases changed after the last approval).
- More simulated-customer cases (only 3).
- The challenge's exact README requirements haven't been shared; README stays in the week 1 layout.

## Gotchas and lessons

- **Grader context:** the judge must see what the agent sees (store policy, store date), or it fails
  correct replies; after a grader fix, `--regrade` the stored baseline before comparing rounds.

- **Shell on this machine:** Bash-tool heredocs mangle backslashes and quotes (regexes broke twice).
  Write Python patch scripts to the scratchpad and run them, or use Edit for exact changes.
- **Python:** always `python -m ...`; launchers are blocked by Smart App Control (D3).
- **SQLite:** use `store.database.connect()` with `with`: it commits or rolls back, then closes. A raw
  `with sqlite3.connect(...)` commits but doesn't close, and Windows then locks the file.
- **Live evals vary** (SubAPI can't set temperature): re-run a failing case before changing code.
- **Read the reply before blaming the agent:** four failures were the check, not the agent
  (phrase lists, negated phrases, outdated allowlists). See EVALS.md "Failures".
- **Adding a skill can outdate other cases:** scope cases list `tools_allowed`, and a premise can stop
  being true (S-05 asked for tracking data that later existed).
- **Schema change:** bump `SCHEMA_VERSION` in `store/database.py`. Never change existing seed order IDs
  (A1001-A1019); evals and tests reference them. Add new IDs instead.
- **P3:** the agent must prepare an action with its tool in the same reply as the offer, or the
  customer has to confirm twice (D13). Keep that line in the base prompt and each writing skill.
- **Local servers:** SubAPI on :8787 (`../subAPI`, `npm start`), API on :8765
  (`python -m support_agent serve`). Restart `serve` after backend changes before `npm run gen:types`.

## Settled: don't redo without new evidence

- LangGraph over Pydantic AI (D5). Rules enforced in tools, not only in prompts (D6).
- No per-turn triage router; skills load on demand, max 3 active (D12, D13).
- P3 confirm-in-code stays on by default; `escalate` is exempt (P4) (D13).
- Returns rules R1-R6 unchanged since week 1; R5 now lives as platform rule P2.

## How the user likes to work

- Uses `/plan` for bigger tasks: plan mode, a few questions with a recommended option, then approval.
- Commits go on a feature branch with clear messages, pushed when asked.
- Wants honest reports: what failed, what was fixed, what is still unverified.
- Documentation rules (README layout, no names) are in CLAUDE.md.

_Last updated: 2026-12-16._
