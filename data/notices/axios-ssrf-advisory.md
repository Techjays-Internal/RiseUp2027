From: axios Security <security@axios.example>
Subject: GHSA-2027-axios-01: SSRF and credential leakage in axios below 1.8.2

Severity: High

Summary: axios versions below 1.8.2 can send a request, including its headers and credentials,
to an unexpected host when a request URL is built from user input. The issue is in the axios
JavaScript/Node.js library only.

Who is affected: any Node.js or browser application that depends on axios with a version below
1.8.2. Python HTTP clients (requests, httpx) and the built-in `fetch` are NOT affected.

Fix: upgrade axios to 1.8.2 or later. Deadline: 31 March 2027.

- axios Security Team
