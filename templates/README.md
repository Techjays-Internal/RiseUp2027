# Reusing the runbook + guardrail kit for another service

The agent, gate, audit log and eval harness are service-agnostic. What is BOS-specific is data:
`policy/taxonomy.json`, `runbooks/*.json`, `policy/guardrails.json`, and the incidents. To adopt it for service X:

1. **Taxonomy.** Copy `taxonomy_entry.template.json` entries into `policy/taxonomy.json`: one per failure mode you can name today.
   Keep `insufficient_evidence`. If a failure has no safe automated fix, set `fix_runbook` to `null`.
2. **Runbooks.** For each fix, copy `runbook.template.json` to `runbooks/<id>.json`. Fill the allow-lists (the resources it may touch),
   the preconditions, and a real rollback sentence. Add the executor branch (plan/do/verify/undo) and the `pre_<name>` checks in
   `bosops/runbooks.py` (SimEnv) -- or in your own env class if you have a real API to call (see `bosops/live.py` for the pattern).
3. **Guardrails.** Copy `guardrails.template.json` to `policy/guardrails.json`. Name your approvers. Keep production in `forbidden_envs`.
4. **Gate tests.** Copy `test_runbook_template.py` per runbook (allow-list, no-approval, rollback). Run `make check`.
5. **Incidents.** Write incidents for each failure mode at least at three difficulties (clean / noisy with a decoy / indirect evidence).
   Capture real ones where you can (`scripts/capture_incident.py` shows how). Put answer keys in `answers/`, never in `incidents/`.
   `tests/test_library.py` checks coverage and that nothing in the agent-visible data names the answer.
6. **Measure before adopting.** `make eval-rules` (free baseline) and an LLM variant. Only trust the agent where it beats the baseline
   on incidents it has not been tuned on, and read `HANDOVER.md` for what we could not test.

Rules that must not be relaxed: the agent side never gets approve/execute; approvals are signed, expiring and single-use;
every runbook has an allow-list, a dry run and a rollback; production stays in `forbidden_envs`.
