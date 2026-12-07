# GST Recon Copilot: build plan (decided: product first, benchmark second)

Decision: build and sell **GST Recon Copilot**; the Agent Bench Kit ([BENCH_SCOPE.md](BENCH_SCOPE.md)) comes
after and serves as proof of quality. See [STRATEGY.md](STRATEGY.md) for the reasoning.

## Product promise
Reconciliation that is **provably correct** (numbers from code), **prioritised by money at risk**, **auditable**
(trace and evidence per invoice), and **cheaper over time** (LLM resolutions become verified rules).

## Phases

| Phase | Goal | Deliverables | Done when |
|---|---|---|---|
| 0. Harden (Week 2 items) | Agent survives real use | per-step cost in trace, loop detection, per-run cost cap, tool timeouts/retries, compact tool output | fault checks by hand pass; avg cost/latency recorded |
| 1. Real inputs | Usable with a firm's actual files | Excel/CSV register adapter with column mapping (Tally/Busy/Zoho exports), GSTR-2B Excel + JSON | a messy sample register reconciles without code changes |
| 2. Hard cases | Give the agent real work | generator plants typos, splits/merges, vendor GSTIN change, credit notes, amendments; tools `find_candidates`, `verify_match`; residue pipeline (propose, verify, human queue) | verified AI-suggested matches measured against the answer key |
| 3. Business value | Why a CA pays | ITC-at-risk ranking per vendor (rules checked with a CA), follow-up drafts, approval queue, nothing auto-sent | ranked list + drafts for the demo dataset |
| 4. Product shell | Something to demo and hand over | thin UI (upload, run, review, approve, export), per-client workspace, audit log, settings (tolerance, model, aliases, templates, cost cap), one-command start, seeded demo | 5-minute demo works from a fresh clone |
| 5. Learning loop | Gets cheaper over time | approved resolutions saved as rules, re-verified each run; 3-month simulation showing tokens per run falling at constant accuracy | chart with numbers |
| 6. Evals (Week 3 playbook) | Prove quality | 50+ generated cases, dev/held-out split, code graders, calibrated judge, trajectory checks, 3 runs, weakened-agent check, `EVALS.md` | baseline vs final table |

Then: build the Agent Bench Kit using this product as its worked example.

## Order if time is short
Phase 0, 1, 2, 6 are the core (robust, realistic, agentic, measured). Phase 3 and 4 make it sellable.
Phase 5 is the differentiator; do it after the shell works.

## Guardrails
- LLM never writes a status or an amount; proposals are verified by code.
- Tool output stays untrusted; injection tests stay in the eval suite.
- Nothing is sent externally without human approval.
- Domain rules (ITC deadlines, Rule 37) validated by a CA before any customer sees them.
- Real client data: prefer local or in-gateway models; no third-party judges on real data.

## Open items
- Is Week 2 (harness) submitted? Phase 0 depends on it.
- A sample real (anonymised) Tally/Excel export for Phase 1.
- A CA contact to validate the ITC rules and the follow-up wording.
- Gateway limits for large eval runs.
