# Bad deploy or config change
A code, config, migration or feature-flag change that lines up with the start of errors.

Signals
- Errors start within minutes of a change in list_deploys.
- New error messages that did not exist before (new exception types, new hostnames, new code paths).
- A config change containing a typo or wrong value.

Actions
- Code deploy: roll back to the previous version (`deployctl rollback <service> --to <previous-version>`).
- Config change: revert the config change (`deployctl config revert <change-id>`).
- Migration: rolling back may not be safe; prefer a forward fix (for example recreate a dropped index).
- Feature flag: turn the flag off if the flag itself causes the load.

Risk: rollback is a write action. Get approval from the incident commander first.
