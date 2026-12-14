# Learning log, Week 3

## What I studied

| Project | What I read | Licence |
|---|---|---|
| HolmesGPT (CNCF Sandbox, from Robusta) | README at github.com/HolmesGPT/holmesgpt (the robusta-dev URL redirects there). Its toolset docs pages returned 404 on 18 Dec, so only the README | Apache-2.0 |
| K8sGPT | README at github.com/k8sgpt-ai/k8sgpt | Apache-2.0 |

No code was copied from either; the patterns below were rebuilt in plain Python for BOS.

## What I took into BOS

| Pattern | Where I saw it | In BOS |
|---|---|---|
| Read-only by default, an agentic loop over evidence "toolsets" (logs, events, metrics) | HolmesGPT: "By design, HolmesGPT has read-only access and respects RBAC permissions" | `triage/tools.py`: five read-only tools, the only ones the loop dispatches (`READ_ONLY_TOOLS`) |
| Evidence gathered by small, named analysers rather than free exploration | K8sGPT's analyzers (pod, deployment, event, log...) with filters to turn them on and off | Tools return compact summaries (a metric's first, last, min, max and largest change) instead of raw dumps, so the model reasons over the change, not 36 numbers |
| Keep large payloads out of the context window | HolmesGPT README | Logs capped at 40 lines and filterable; metrics summarised |
| Redaction before sending to a model | K8sGPT `--anonymize` masks names, restores them in the output, and is honest that events and logs are not masked | Not built (incidents are synthetic). Recorded in HANDOVER.md as a gap before real BOS logs go to a hosted model |

## What I changed and why

- **Writes go through runbooks and a gate, not through tools.** HolmesGPT's write paths (a remediation MCP
  toolset, opening PRs) are described without an approval step in the README. For BOS the brief asks for
  actions that cannot bypass runbooks or approval, so the agent gets no write tool at all; its report
  names a runbook, and `runbooks/gate.py` enforces allow-list, schema, environment, dry run, a named human
  approval bound to the parameter hash, rate limits and rollback.
- **Measured accuracy.** Neither README describes an accuracy benchmark (HolmesGPT has a
  `run_benchmarks_local.py` file, not explained). I built the incident library with known root causes
  and a scorer (`eval/run_eval.py`), including hard incidents with red herrings.
- **Grounding is checked, not trusted.** Every evidence id the agent cites must exist and must have been
  returned to it by a tool in that run; the scorer counts violations.
- **Runbooks as operator guidance.** HolmesGPT treats runbooks as documents to read (Confluence, Slab).
  Here a runbook is executable: parameter schema, preconditions, exact commands, rollback.

## From Week 2, reused

- The record/replay idea came from Week 2's rule that evidence must reproduce from a fresh clone: model
  responses are recorded once and replayed with a hash check, like committed raw results.
- Two incidents are real Week 2 events (INC-07, the GPU still held by vLLM; INC-09, the hosted model
  retired), and the Week 2 approval loop (plan, review, named approver, log) is the model for the gate.
