# Runbook and guardrail templates

Copy these to put another service behind the same triage agent and approval gate. Nothing in
`runbooks/gate.py` is BOS-specific: the service shows up only in the runbook files, the policy and the
backend's `check()`/`act()` names.

## To add a service

1. **Policy.** Copy `policy.template.json` to `guardrails/policy.json` (or a per-service file) and set the
   approvers, environments and limits. Start strict: 2 actions per incident, 15-minute approvals.
2. **Runbooks.** For each fix you'd trust a script to do at 3 a.m., copy `runbook.template.json` into
   `runbooks/catalog/<name>.json`. Rules that keep it safe:
   - every parameter is an `enum`, a bounded `int` or an anchored `pattern`; free text never reaches a command;
   - at least one precondition that would make the action wrong if false (the deploy is the latest, the
     key exists, the service is running);
   - a rollback for anything with state, or a `rollback_note` saying why there is none;
   - `environments` never includes production until the team has a record of the runbook on staging.
3. **Backend.** Implement the `check` and `action` names you used, in a class with `state`, `check(c)` and
   `act(step, snapshot)` (see `runbooks/sim.py`). The simulated backend is what the tests use; a live one
   runs the `command` over SSM.
4. **Tests.** Copy `tests/test_gate.py` and point it at an incident of the new service. Keep the refusal
   tests: unlisted runbook, out-of-schema parameter, forbidden environment, no approval, self-approval,
   expired approval, tampered proposal, rate limit, failed step rolls back.
5. **Incidents.** Add recorded incidents with a `truth.json` for the new service and run `eval/run_eval.py`
   to measure the agent before trusting it.

## What a runbook must not be

- A shell: no `command` built from free text, no "run this script" runbook.
- A secret, network or IAM change: those go to a human through a reviewed plan (Week 1's loop).
- Something whose safe rollback you can't describe.
