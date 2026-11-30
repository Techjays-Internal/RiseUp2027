# CLAUDE.md: Bug Hunter

Bug Hunter is an AI QA team for our own web apps. Persona agents explore a running app and find bugs from a user's point of view. An error listener turns crashes into bugs. Every bug is **proven** with a failing Playwright test before anything else happens. Fixes are made in a sandbox, verified, and turned into a PR only after a human approves. Rejections become rules (Skillsmith), so the system improves.

This repo is a 3-week bootcamp build (Rise Up 2027). Demos are on Sat Dec 5, 12 and 19, 2026. The order of work is the loop in `loop/`.

## Golden rules (never break these)

1. **Never `git push`, add a remote, or create a GitHub repo without asking Anamul first.** Local commits are fine and encouraged.
2. **Never send anything outside this machine** (issues, PRs, messages, uploads) without asking first. The one exception is model API calls made by the agent at runtime.
3. **Public or synthetic data only.** No customer data, real names, or secrets in code, fixtures, prompts, logs or commits.
4. **Secrets live only in `.env`** (gitignored). Never print them, never write them to `runs/`, never mount them into a sandbox container.
5. **The model is set in ONE place:** `model:` in `bughunter.config.yaml`. No model names anywhere else in code. Read it through `src/config.ts`.
6. **Exact version pins.** No `^` or `~` in any `package.json`. Do not upgrade a pinned package unless a task says so. If you must, record why in `GOTCHAS.md`.
7. **The agent under test must never see `golden/`** or planted patches. Builders and verifiers of this repo may read and write `golden/`. Explorer and prover see no source; the fixer sees only a copy of the target's source. `src/` never reads `golden/`.
8. **Never weaken a test to make it pass.** No `test.skip`, deleted assertions, loosened expectations, or extra retries. If a test is wrong, say so in `GOTCHAS.md` and stop.
9. **Log as you go.** Any surprise, workaround or version quirk goes in `GOTCHAS.md`. Anything another team could lift goes in `REUSE.md`. These feed the Friday write-ups.

## How to work

- Requirements come from the bootcamp playbook, kept outside this repo. Never copy it or the bootcamp email into the repo.
- `README.md` covers the problem, setup, how to run the agent and how to run the evals. `DECISIONS.md` records dated choices and reasons.
- The order of work is `loop/` (see `loop/START.md`), not `PLAN.md`. Commit as `<step id>: <what>`.
- Stack: exact pins stay; new packages needed by a loop step or `loop/UI-GUIDELINES.md` are allowed and recorded in `DECISIONS.md`.
- If a test run fails, re-run only the failing tests while fixing; run the full suite once at the end of the task.
- If a step cannot be done, write why in `loop/evidence/<id>/blocked.txt` and stop.
- Keep code small and boring. TypeScript, ES modules, no classes where a function will do.

## Stack (pinned, checked on npm 2026-12-01)

Runtime: **Node.js 24 LTS** (needs >= 22.22 because of promptfoo, vitest and better-sqlite3). **Docker 28+** for the sandbox.

### Agent (root `package.json`)

| Package | Version | Why |
| --- | --- | --- |
| `deepagents` | 1.17.1 | Agent runtime: sub-agents, skills (SKILL.md), memory, approvals, file and shell tools |
| `langchain` | 1.6.8 | Peer of deepagents |
| `@langchain/core` | 1.5.1 | Peer of deepagents |
| `@langchain/langgraph` | 1.7.5 | Checkpointing and interrupts under deepagents |
| `@langchain/anthropic` | 1.6.6 | Default model provider |
| `@langchain/openai` | 1.8.5 | Week 3 model swap (needs Node >= 22) |
| `@langchain/google-genai` | 2.3.7 | Week 3 model swap |
| `@langchain/mcp-adapters` | 2.0.3 | Load MCP tools (Playwright, later GitHub and Sentry) as LangChain tools |
| `@modelcontextprotocol/sdk` | 1.32.2 | MCP client |
| `@playwright/mcp` | 0.0.86 | Browser tool for persona agents |
| `@playwright/test` | 1.65.1 | Repro tests, video, traces |
| `playwright` | 1.65.1 | Browser runtime (same version as test runner) |
| `zod` | 4.6.7 | Config and output schemas |
| `yaml` | 2.9.1 | Read `bughunter.config.yaml` |
| `tsx` | 4.23.15 | Run TypeScript directly |
| `typescript` | 7.0.2 | Type-check only (`tsc --noEmit`). TS 7 is the native compiler; if it misbehaves with a dependency's types, note it in GOTCHAS |
| `vitest` | 5.1.2 | Unit tests for our own code |
| `promptfoo` | 0.126.0 | Week 3 evals (installed now, used later) |

### Demo app (`demo-app/package.json`)

| Package | Version |
| --- | --- |
| `express` | 5.3.0 |
| `better-sqlite3` | 13.2.0 |
| `react`, `react-dom` | 19.3.1 |
| `vite` | 8.4.0 |
| `@vitejs/plugin-react` | 6.3.0 |
| `@playwright/test` | 1.65.1 |

### Week 2 (do not install yet)

`@sentry/node` 11.21.0, `@sentry/react` 11.21.0, `@spotlightjs/spotlight` 4.12.1 (free local error viewer), `@sentry/mcp-server` 0.51.0 (needs Node >= 22.15). GlitchTip (self-hosted, Sentry-compatible) is the fallback. NVIDIA OpenShell 0.1.10 is an optional sandbox upgrade.

## Architecture (Week 1 scope in bold)

```
bughunter.config.yaml  ->  src/config.ts (zod)  ->  src/model.ts (only place a model is created)
src/hunt.ts            CLI entry: npm run hunt -- --persona <name> --bugs 1,2,5
src/orchestrator.ts    **createDeepAgent: main agent + persona sub-agents, budgets**
src/personas.ts        **loads personas/*.md into sub-agent prompts**
src/tools/browser.ts   **Playwright MCP tools via @langchain/mcp-adapters**
src/prover.ts          **writes + runs tests/repro/<id>.spec.ts, 3 runs, must fail 3/3**
src/trace.ts           **runs/<runId>/run.json: steps, tool calls, tokens, cost**
src/dedupe.ts          **merge duplicate findings**
src/sandbox/docker.ts  Week 2: custom sandbox backend, execute() via `docker exec`
src/fixer.ts, verifier.ts, approval.ts, pr.ts, listener.ts, skillsmith/   Weeks 2-3
scripts/eval-week1.ts  **scores runs against golden/ (recall, false alarms, repro validity)**
```

### Agent runtime: headless Claude Code (from 2026-12-02, replaces Deep Agents)

- `src/orchestrator.ts` runs `claude -p` on the developer's subscription login. The Deep Agents and LangChain pins and diagram above are the original plan and are unused.
- Keep the lock-down: `--restricted`, `--tools ""`, `--strict-mcp-config`, empty working folder, an allow list of browser tools, code and network tools disallowed.
- Never use `--bare` (it ignores the subscription login).

## Config

`bughunter.config.yaml` is the only config. The model line is the only place a model is chosen.

## Commands

| Command | What it does |
| --- | --- |
| `npm run demo:dev` | Start TaskDeck on http://localhost:3000. `BUGS=1,2,5` env turns seeded bugs on |
| `npm run demo:test` | TaskDeck's own baseline Playwright tests (all bugs off) |
| `npm run golden:verify` | For each seeded bug: its oracle test fails with the bug on and passes with it off |
| `npm run hunt -- --persona keyboard-kai --bugs 1,2` | Run one persona against the app with the given bugs on |
| `npm run eval:week1` | Score the latest runs against `golden/` |
| `npm test` | Unit tests (vitest) |
| `npm run check` | `tsc --noEmit` |

## Folder map

- `demo-app/`: TaskDeck, the synthetic app with flag-controlled seeded bugs
- `personas/`: one markdown file per persona (editable by humans and later by Skillsmith)
- `skills/`: SKILL.md files (empty in Week 1)
- `tests/repro/`: tests written by the agent's prover
- `golden/`: answer key: seeded bug specs, oracle tests, cases. **Hidden from the agent**
- `runs/`: run records (gitignored)
- `GOTCHAS.md`, `REUSE.md`: running notes for the write-ups
