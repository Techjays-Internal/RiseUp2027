# Guardrails for an ops agent: the checklist, and where each one is enforced

Reuse for another service: copy `agentops/`, swap the evidence collector and the runbooks, keep every
line below. Each guardrail is in **code**, not in the prompt, and has a test in `agentops/tests/test_gate.py`.

| Guardrail | What it stops | Enforced in |
|---|---|---|
| The model gets only read tools | Any action the model decides on its own | `triage/agent.py` `READ_TOOLS`; test: exact tool list |
| The agent's code can't import the executor | A future tool quietly acting | test: AST check of every `triage/*.py` |
| Tools take typed parameters, never a command string | Shell injection, "just run this" | `triage/tools.py` (no subprocess/os import, tested) |
| Evidence paths stay inside the incident folder; unknown environments refused | Reading the laptop's files | `Evidence.path` |
| Every tool result capped (6,000 characters) with a note | Context blow-up, cost | `Toolbox.call` |
| An identical repeated call is refused; a fixed number of tool rounds, then tools withheld | Loops, cost | `Toolbox.call`, `agent.MAX_STEPS` |
| Every evidence quote must appear in a tool result | Invented evidence in the report | `agent.check_report` |
| A file path in a proposal must appear in the evidence | Guessed paths for destructive runbooks | `tools.t_propose_fix` (found by the evaluation) |
| Only runbooks in `runbooks/`, parameters checked against allow-lists and patterns | Unknown actions, wrong targets, `../` paths, system logs | `gate/runbooks.validate` |
| Approval typed by a person at a terminal | Automation approving itself | `gate/execute.main` (refuses without a TTY) |
| Approval signed with a key outside the repo, bound to the exact proposal, 15 minutes, single use | Forged, stale, reused or swapped approvals | `sign_approval`, `check_approval` |
| Sandbox account check right before acting | Running against the wrong (client or production) account | `check_sandbox` |
| At most 3 actions per environment per hour | A runaway sequence of "fixes" | `check_rate` |
| Preconditions re-checked at execution; a timeout per runbook | Acting on a world that changed since the proposal | `execute`, `timeout_s` |
| Every proposal, dry run, approval, refusal and action appended to an audit log | Unaccountable changes | `gate/execute.audit` -> `audit/actions.jsonl` |
| Keys and tokens masked on the host before evidence leaves it | Secrets in evidence, prompts and the repo | `collect/snapshot.sh` (last step) |

Blast radius, as built: environments `staging` and `staging-model` in the sandbox account only; on them, only
the services, files and keys the four runbooks name; at most 3 actions an hour each; each runbook has a timeout.
