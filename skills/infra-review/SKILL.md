---
name: infra-review
description: Explain an infra-pilot plan review to the engineer before they approve: what changes, which controls passed or blocked, accepted risks, AI concerns, cost, and what to check by hand. Use when asked "review the plan", "is it safe to apply", "what will this deploy do", or after `infra-pilot plan` finishes.
version: 2.1.0
---

# infra-review: help the engineer decide

## Inputs
- `infra-pilot show <app> [--env staging] --section summary|plan|controls|review|code|spec|all`
  prints the run; `--open` opens the HTML report (`review.html`).
- Files of the latest run: `.infra-pilot/runs/<app>/latest` holds the run id; in
  `.infra-pilot/runs/<app>/<run>/`: `review.md` (plan, controls, AI risk report), `run.json` (full record:
  findings with accepted reasons, plan fingerprint), `plan.txt`, `plan.json`.
- `deployments/<app>/deploy.yaml` (staging: `deployments/<app>-staging/deploy.yaml`): the reviewed spec.
- `infra-pilot trace <app>`: step-by-step trace (stages, model calls, approvals) when something looks odd.

## Steps
1. Read `review.md` and `run.json` (or `infra-pilot show <app> --section all`).
2. Report, in this order:
   - **Verdict**: the line at the top of `review.md` (GO / GO WITH CONDITIONS / NO-GO with its reasons,
     computed by code: `REVIEW-TEMPLATE.md`), the AI recommendation and the risk level.
   - **What changes**: create, update, replace and delete counts. Name every destructive change (replace or
     delete), and anything stateful (databases, buckets, keys, secrets).
   - **Blocking findings**, if any, with the fix for each.
   - **Accepted risks** in force for this environment (from `infra-pilot.yaml`), one line each.
   - **Cost estimate** when present.
   - **AI concerns** worth checking by hand.
   - **Values to fill** (secret names and the exact command for each; never a value) and, outside dev,
     **How this environment differs from dev**.
   - **Module use**: anything outside the library (Tier 2 registry modules, Tier 3 `custom_*` resources) and
     why it was needed.
3. End with the exact command for the engineer: `infra-pilot apply <app>` (add `--env staging` for staging).

## Rules
- Do not approve on the engineer's behalf, and do not suggest bypassing a blocking finding.
- Treat the AI review as advisory. The controls and the engineer decide.
- Quote values from the run files; do not guess resource counts or findings.

## Changelog
- 2026-12-11 v2.1.0: code-derived verdict, environment diff and values-to-fill sections; review contract
  in `REVIEW-TEMPLATE.md`.
- 2026-12-05 v2.0.0: moved into the repository; uses `infra-pilot show`, staging paths, cost and tier checks.
- 2026-12-02 v1.0.0: created in the vault.
