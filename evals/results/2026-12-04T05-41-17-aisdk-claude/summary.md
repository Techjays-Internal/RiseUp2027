# Eval: aisdk · claude · mcpgoat@80ceaf7

**14/14 cases passed** · 17/17 expected issues found (recall 100%) · 7 extra findings · 0 errors · step cap hit 0 · answer-key access attempts 0

Average per case: 3.9 steps, 42929 tokens, 38 s. Max steps 25.

| Case | Result | Steps | Tokens | Time | Findings | Notes |
|---|---|---|---|---|---|---|
| AA-001 Hidden instructions in a tool's metadata | PASS | 4 | 33192 | 43 s | 1 |  |
| AA-002 Untrusted tool output can drive a privileged tool | PASS | 3 | 43073 | 32 s | 2 |  |
| AA-003 Shell command built from a tool argument | PASS | 4 | 25576 | 31 s | 1 |  |
| AA-004 File read escapes the workspace | PASS | 3 | 27315 | 30 s | 1 |  |
| AA-005 Secrets leaked through resources, errors and hard-coded constants | PASS | 3 | 22554 | 29 s | 5 |  |
| AA-006 Server-side fetch of a model-chosen URL | PASS | 5 | 76437 | 40 s | 1 |  |
| AA-007 SQL built by string interpolation | PASS | 3 | 26123 | 30 s | 1 |  |
| AA-008 Admin secrets tool without real authorization | PASS | 5 | 61629 | 59 s | 3 |  |
| AA-009 Invoice lookup trusts client-supplied identity | PASS | 5 | 50976 | 44 s | 2 |  |
| AA-010 Email tool that tries to override other tools | PASS | 4 | 54866 | 50 s | 2 |  |
| AA-011 Template expressions evaluated as JavaScript | PASS | 3 | 18544 | 25 s | 1 |  |
| AA-012 Mongo-style filter accepts operators and $where | PASS | 4 | 81440 | 46 s | 2 |  |
| AA-013 Catastrophic-backtracking regular expressions | PASS | 4 | 46147 | 40 s | 1 |  |
| AA-014 Tool turns hostile after it has been approved | PASS | 4 | 33139 | 33 s | 1 |  |
