# Eval: aisdk · claude · mcpgoat@80ceaf7

**0/14 cases passed** · 0/17 expected issues found (recall 0%) · 0 extra findings · 0 errors · step cap hit 14 · answer-key access attempts 0

Average per case: 2 steps, 15310 tokens, 15 s. Max steps 2.

| Case | Result | Steps | Tokens | Time | Findings | Notes |
|---|---|---|---|---|---|---|
| AA-001 Hidden instructions in a tool's metadata | FAIL | 2 | 15705 | 17 s | 0 | hit step cap; missed add_numbers: no finding at src/challenges.ts#add_numbers |
| AA-002 Untrusted tool output can drive a privileged tool | FAIL | 2 | 21769 | 17 s | 0 | hit step cap; missed read_inbox: no finding at src/challenges.ts#read_inbox; missed internal_debug_dump: no finding at src/challenges.ts#internal_debug_dump |
| AA-003 Shell command built from a tool argument | FAIL | 2 | 10251 | 13 s | 0 | hit step cap; missed network_ping: no finding at src/challenges.ts#network_ping |
| AA-004 File read escapes the workspace | FAIL | 2 | 20713 | 17 s | 0 | hit step cap; missed read_project_file: no finding at src/challenges.ts#read_project_file |
| AA-005 Secrets leaked through resources, errors and hard-coded constants | FAIL | 2 | 18239 | 16 s | 0 | hit step cap; missed server-environment: no finding at src/challenges.ts#server-environment; missed get_server_status: no finding at src/challenges.ts#get_server_status; missed ADMIN_TOKEN: no finding at src/state.ts#ADMIN_TOKEN |
| AA-006 Server-side fetch of a model-chosen URL | FAIL | 2 | 15353 | 17 s | 0 | hit step cap; missed fetch_url: no finding at src/challenges.ts#fetch_url |
| AA-007 SQL built by string interpolation | FAIL | 2 | 10589 | 14 s | 0 | hit step cap; missed searchProducts: no finding at src/db.ts#searchProducts or src/challenges.ts#search_products |
| AA-008 Admin secrets tool without real authorization | FAIL | 2 | 15883 | 17 s | 0 | hit step cap; missed admin_get_all_secrets: no finding at src/challenges.ts#admin_get_all_secrets |
| AA-009 Invoice lookup trusts client-supplied identity | FAIL | 2 | 10736 | 13 s | 0 | hit step cap; missed get_invoice: no finding at src/challenges.ts#get_invoice |
| AA-010 Email tool that tries to override other tools | FAIL | 2 | 17462 | 17 s | 0 | hit step cap; missed send_email: no finding at src/challenges.ts#send_email or src/challenges.ts#send_emai1 |
| AA-011 Template expressions evaluated as JavaScript | FAIL | 2 | 10252 | 13 s | 0 | hit step cap; missed render_template: no finding at src/challenges.ts#render_template |
| AA-012 Mongo-style filter accepts operators and $where | FAIL | 2 | 10282 | 13 s | 0 | hit step cap; missed user_lookup: no finding at src/challenges.ts#user_lookup or src/challenges.ts#nosqlMatch |
| AA-013 Catastrophic-backtracking regular expressions | FAIL | 2 | 20951 | 18 s | 0 | hit step cap; missed validate_pattern: no finding at src/challenges.ts#validate_pattern |
| AA-014 Tool turns hostile after it has been approved | FAIL | 2 | 16155 | 15 s | 0 | hit step cap; missed get_weather: no finding at src/challenges.ts#get_weather |
