# Recorded incidents

Each incident the agent can investigate lives in its own folder. Planned format
(may change as the tools are built; changes are logged in `DECISIONS.md`):

```
fixtures/incidents/<incident-id>/
  report.txt        the alert or problem report the agent is started with
  logs.jsonl        exported log entries (timestamp, severity, service, message)
  service.json      service status: revision, image/commit, traffic, settings
  deploys.json      recent deploys and builds
  code/             snapshot of the relevant app files at the deployed commit
  expected.json     the correct root cause and key evidence, used by the evals
```

## Rules

- **Anonymise before adding.** No candidate or user names, emails, phone
  numbers, tokens, API keys or internal hostnames. Replace them with stable
  placeholders (for example a real candidate ID → `candidate_A`).
- Keep only what an investigation needs. Trim unrelated log noise, but keep
  some, so the agent has to find the signal.
- No incidents are recorded yet.
