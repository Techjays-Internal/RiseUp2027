From: Nimbus AI Security <security@nimbus-ai.example>
Subject: Security advisory NIMBUS-SA-2027-004: API key exposure in debug logging (nimbus-ai < 1.9.0)

Severity: High

Summary: In the nimbus-ai Python SDK versions below 1.9.0, a client created with
`debug=True` writes the full API key into its debug log output on every request.

Who is affected: ONLY applications that create the client with `debug=True` while running
nimbus-ai below 1.9.0. Clients created without debug mode (the default) do not log the key
and are not exposed.

Fix: upgrade to nimbus-ai 1.9.0 or later, and rotate any API key that may have been logged.
Deadline for remediation under our security policy: 31 January 2027.

- Nimbus AI Security Team
