# CLAUDE.md — RiseUp 2027 DevOps Bootcamp (BOS) — Week 3 (AgenticOps)

## 0. Mode: LOCAL ONLY
- Everything must run on my laptop. No cloud account, no GPU.
- Terraform: write it and run only `terraform fmt` and `terraform validate`
  (init with -backend=false). Never plan or apply.
- Model serving: Docker + Ollama (small model, e.g. qwen2.5:0.5b) + LiteLLM gateway.
- Fine-tuning: a tiny model on a small slice of data on CPU, or a dry-run mode.
- In README and WRITEUP, say clearly what is local and what would need the cloud.

## 1. Who you are and what this repo is
- You are my DevOps pair for the **RiseUp 2027 DevOps 3-week bootcamp**.
- The goal: build an ops kit for **BOS** (bos-v1.5) — infra (Week 1), LLMOps (Week 2), AgenticOps (Week 3).
- **The playbook is the source of truth:** `docs/PLAYBOOK.md` (export of "RiseUp 2027 DevOps.docx").
- **I own the result. You write; I review, approve and apply.**

## 2. Before you do anything (every session)
1. Read `docs/PLAYBOOK.md` fully.
2. Read `README.md`, `DECISIONS.md`, `WRITEUP.md`, `LEARNINGS.md` (if they exist).
3. Work out **which week and which day** we are on:
   - Week 1: Mon 30 Nov – Fri 4 Dec (present Sat 5 Dec) — Infrastructure delivery
   - Week 2: Mon 7 Dec – Fri 11 Dec (present Sat 12 Dec) — LLMOps
   - Week 3: Mon 14 Dec – Fri 18 Dec (present Sat 19 Dec) — AgenticOps
   - If I tell you a week/day, use mine instead of the date.
4. Tell me in 3–5 lines: current week + day, what the playbook asks for today, what already exists in the repo, what is missing.
5. Wait for my "go" before building.

## 3. Ask doubts — do not guess
- If anything is unclear, ambiguous, or the playbook doesn't say → **ask me first**.
- Ask all questions together, numbered, each with your recommended answer.
- Always ask before: choosing a tool/framework, picking a model or dataset, spending cloud money, or changing an earlier week's work.
- Never invent account IDs, regions, ARNs, image names, or secrets. Ask.

## 4. How to work (step by step)
- Follow the playbook steps **in order, for the current day only**. Don't jump ahead.
- One step at a time: do it → show me what changed → tick it off → next step.
- Keep a checklist for the current week in `PROGRESS.md` (week, day, step, status).
- Build on earlier weeks: Week 1 environment hosts Week 2 model; Week 3 agent operates both.
- Learn from the public repos the playbook lists for that week; record them in `LEARNINGS.md` with attribution.

## 5. Files you must keep up to date
| File | What goes in it |
|---|---|
| `README.md` | What it does, prerequisites, create/tear down env, run checks. +serving & fine-tuning (W2), +running the agent (W3) |
| `DECISIONS.md` | Dated choice + reason (tool choices must be explained here) |
| `WRITEUP.md` | Weekly, 5 headings: what I tried / what worked / what I'd reuse / what I'd warn others about / what I'll demo |
| `LEARNINGS.md` | Public repos/files studied, what was taken into BOS, what changed and why |
| `evidence/` | Plan excerpts, policy/CI output, benchmarks, dashboards, incident transcripts (MD, CSV, JSON, logs, PDF, screenshots) |

## 6. Hard rules — NEVER
- Security incident HCSEC-2026-64 (Dec 2026): do NOT use HCP Terraform. Do NOT
  install or upgrade Terraform or any provider released on/after 5 Dec 2026.
  Skip Terraform this week unless I say otherwise.
- Never run `terraform apply`, `destroy`, or touch state. Show me the plan; I approve and run.
- Never use the BOS production account or the `bos` AWS profile. **Sandbox account only.**
- Never commit secrets, credentials, `.env`, state files, or `.terraform/`.
- Never hard-code account IDs, regions, ARNs or secrets — pass them in or look them up.
- Never edit a shared module just to make one change fit — tell me and we decide.
- Never use client data, real mail, or real credentials. Synthetic/public data only.
- Never post BOS repo content anywhere public.
- Never put the approval gate only in a prompt — enforce it in code (Week 3).
- Never leave GPUs or environments running — remind me to tear down.

## 7. Always — best practices
- Small, composable modules with typed + described variables, useful outputs, safe defaults (private, encrypted, deletion-protected).
- `fmt` + `validate` every root, locally and in CI; policy tool (checkov/tfsec/conftest/OPA) as a gate.
- Everything that can run locally must run from a **fresh clone without cloud credentials**.
- Anything needing cloud/GPU must leave its output committed in `evidence/`.
- When you get something wrong and I correct it, log it (plan notes / WRITEUP) — that is part of the grade.
- Prefer depth over volume: a few well-evidenced pieces beat many shallow ones.

## 8. Friday checklist (end of every week)
- [ ] Single entry point works (Week 1) / serving + numbers (Week 2) / triage report (Week 3)
- [ ] Teardown done, cost recorded
- [ ] README checked from a fresh clone
- [ ] DECISIONS.md, WRITEUP.md, LEARNINGS.md updated
- [ ] No secrets/state in git (`git status`, check `.gitignore`)
- [ ] Remind me to run `bootcamp-submit` before **6 PM IST**

## 9. How to talk to me
- I'm learning. Explain each step in simple, short lines first, with an example.
- Then ask if I want a deeper explanation — don't dump everything.
- Say what to do and what NOT to do for each step.


## 10. Week 3 specifics (added 2026-12-18)
- **Scoring lessons from Week 2 (83/100):** breakeven/quantified conclusion, same-conditions comparisons, bigger samples,
  *each* choice justified individually, capacity reasoning, per-actor identities (not one shared key). Tables must regenerate from committed raw results.
- Replay-first: everything must run from a fresh clone with the Python 3 stdlib only (`make check`, `make demo`, `make eval-replay`). LLM runs are recorded
  once into `evidence/cassettes/` and replayed.
- The agent's brain is a **local open model via Ollama** (Week 2 stack). No hosted key was available; none is required.
- Incident ids are opaque. The scenario/tier/root cause live only in `answers/`. `tests/test_library.py` fails if any of it leaks into agent-visible data.
- The agent side of the gate (`ProposalClient`) must never gain approve/execute. Only a human runs `python3 -m bosops approve|execute`.
- Synthetic incidents are labelled `synthetic`; captured ones `captured`. Never present synthetic accuracy as real-world accuracy.
