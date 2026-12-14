# Progress: Week 3 (AgenticOps), local-only

Week 1 skipped, Week 2 done (83/100). Everything runs on the laptop: stdlib Python + the Week 2 Ollama container.

## Monday: incident library
- [x] 11 failure modes x 4 difficulty tiers = 44 synthetic incidents with logs, metrics, deploy history (`incidents/`), generated deterministically (`scripts/generate_incidents.py`)
- [x] Answer keys kept outside the agent's reach (`answers/`), opaque ids (after a leak bug, see DECISIONS)
- [x] Hard cases: decoy deploys, decoy errors, compound (completed migration vs quota), missing logs, rewritten vocabulary
- [x] BOS-alert-derived incidents: mail not read, Brain events stuck, disk filling, cert expiring + bad deploy, model OOM, retry storm, cold start, snapshot I/O
- [x] One captured (real) incident: OOM kill on the Week 2 Ollama (`scripts/capture_incident.py oom`); a first cold-start capture was not a real fault and was dropped
- [x] Studied HolmesGPT and K8sGPT (`LEARNINGS.md`)

## Tuesday: triage loop
- [x] Read-only tools with evidence ids (`bosops/store.py`), safety tests
- [x] Hypotheses with confidence, cited evidence, confirm / rule-out (`bosops/agent.py`), grounding check
- [x] Offline/dry-run: replay of recorded incidents, and cassette replay of recorded LLM runs
- [x] Step-by-step trace for every run (`evidence/traces/`)

## Wednesday: runbooks and approval gate
- [x] 9 allow-listed, parameterised runbooks with preconditions, dry run, verify, rollback (`runbooks/`)
- [x] Gate enforced in code, signed single-use approvals (`bosops/gate.py`), 36 gate tests
- [x] Proposal / approval / action audit log, hash-chained (`bosops/audit.py`)

## Thursday: guardrails and evaluation
- [x] Blast radius, rate limits, timeouts (`policy/guardrails.json`), templates (`templates/`)
- [x] Run across the library, before/after table (`evidence/reports/accuracy_table.md`), 8 variants, 2 regressions kept as evidence

## Friday: ship
- [x] Final run + committed triage reports (`evidence/reports/triage/`)
- [x] HANDOVER.md, DEMO.md, WRITEUP.md, README
- [x] Teardown done (containers + Colima stopped; VM had been resized to 6 CPU / 8 GB, README's `colima start --cpu 2 --memory 4` resets it); fresh-clone check passed on Python 3.9 and 3.14; no secrets/state in the tree
- [ ] `bootcamp-submit`: **you** run it (not run by me; nothing is committed yet; `week3` is a fresh git repo with no commits)
