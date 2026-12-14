@AGENTS.md

# Nextday (Next.js) — project rules

## Theme and colours

The palette is fixed. Do not introduce other brand colours.

| Role            | Colour         | Hex       | Tailwind token                                               |
| --------------- | -------------- | --------- | ------------------------------------------------------------ |
| Primary         | Mocha brown    | `#5b4632` | `primary` (`primary-strong`, `primary-soft`, `primary-tint`) |
| Primary partner | Champagne gold | `#f4d9a0` | `gold` (`gold-soft`, `gold-ink`)                             |
| Secondary       | Amber          | `#c8792c` | `accent` (`accent-strong`, `accent-soft`, `accent-ink`)      |
| Status: success | Muted sage     | `#8aa05a` | `success` (`success-soft`, `success-ink`)                    |

Neutrals are warm, to sit with mocha: `canvas`, `surface`, `surface-muted`, `line`, `line-strong`,
`ink`, `ink-soft`, `muted`, `faint`.

Rules:

- All tokens live in `@theme` in `src/app/globals.css`. Change colours there, nowhere else.
- In components use role names only (`bg-primary`, `text-gold`, `bg-accent-soft`). Never raw hex or
  `rgb()` in class names. The only exception is SVG chart strokes/fills in
  `src/components/landing/mini-charts.tsx` and the matplotlib palette in
  `src/server/integrations/sandbox/docker.ts` (`CHART_PALETTE`), which must use the same hex values as the tokens.
- Primary buttons: mocha background with champagne-gold text. On a mocha surface, flip it: gold
  background with mocha text.
- Amber (`accent`) is for highlights: key words, the logo dot, focus rings, gauges, "live" dots.
  Don't use it for large surfaces.
- Status badges: success = done/confirmed, primary = placed/in progress, accent = shipped/warning.
- Surfaces are frosted white cards (`glass`, `glass-strong` utilities, `rounded-card`) on the warm
  canvas.

## Conventions

- Next.js 16 App Router, React 19, TypeScript, Tailwind CSS 4 (CSS-first `@theme`), Biome.
- Forms: react-hook-form + Zod schemas in `src/lib/validation/`.
- Use `cn()` from `src/lib/cn.ts` to merge classes; routes come from `src/lib/routes.ts`.
- Sample and demo data must be synthetic.
- No code comments (no `//`, `/* */`, JSDoc or JSX comments) unless the user explicitly asks for one.
  Use clear names instead. Tool directives like `biome-ignore` are the only exception.
- Server code lives in `src/server/` by layer: `config/`, `db/`, `models/`, `repositories/`,
  `services/`, `mappers/`, `agents/`, `integrations/`, `http/`, `security/`, `telemetry/`, `utils/`. Every file there
  imports `"server-only"`.
- Import aliases (tsconfig `paths`, also used by the eval loader): `@/` → `src/`, `@public/` → `public/`, `@evals/` → `evals/`, `@server/` → `src/server/`,
  `@agents/` → `src/server/agents/`, `@marketing/` → the marketing agent folder, `@procurement/` → the procurement
  agent folder, `@analyst/` → the data analyst folder. Use an alias for anything
  outside the current folder and `./` only for files in the same folder. Add a new alias in `tsconfig.json`
  when a new agent subtree gets deep.
- API routes stay thin: `handle()` + `parseJson()` + `requireApiUser()`, then call a service.
  Only repositories query MongoDB. Errors for users are `HttpError`s with a plain, professional message.
- Agents take storage via `AgentStores` and reuse `agents/shared/` (model, context, memory tools).
- Agent hierarchy: `orchestrator/` is the only agent that answers the user. Folders mirror the hierarchy:
  every agent's children live in its own `subagents/<name>/` folder, at any depth
  (`orchestrator/subagents/marketing/subagents/verifier/`). Each agent folder has
  `agent.ts`, `prompts.ts` and `skills/<skill-name>/SKILL.md` (Strands `AgentSkills`; the folder name must
  equal the skill `name`). Build agents with `createAgent()`; parents call children through
  `delegateTo()` and children report back in their final text.
- Anything public (publishing a post) needs the owner's explicit approval, enforced in code, not only
  in prompts.
- Before finishing a change run `npm run lint`, `npm run typecheck` and `npm test` (model-free). Don't start
  the dev server; the user runs it. `npm run agent`, `npm run raw-loop` and `npm run eval:*` call the model:
  only run them when the user asks.
- Agents with side effects take a ports object (`procurement/ports.ts`, `marketing/ports.ts`) with a MongoDB
  implementation in `services/` and an in-memory one for evals and tests. Evals must never publish or order for real.
- Chat analysis numbers come only from the data analyst's tools (`sales-analysis.ts`, TimesFM via `forecast.service.ts`);
  model-written code runs only in the Docker sandbox, never in the app process.
- Harness (Week 2, `docs/HARNESS.md`): every chat turn goes through `guardrails/input.ts` and `guardrails/output.ts`;
  agents get a tool budget. A new tool that acts outside the chat needs an in-tool check and a budget entry; a new
  guardrail needs cases in `evals/guardrails/cases.ts`. Keep `docs/HARNESS.md` current.
- Procurement prices, stock limits and message limits are enforced in code (`applyQuote`, `reserve`,
  `MAX_MESSAGES`). Keep the pipeline nodes deterministic; model calls belong inside agents only.

## Bootcamp grading rubric (Rise Up 2027)

Every week is scored from the repo alone; graders don't run Docker or sign up. There is one README, at the repo root (`../README.md`);
keep its links rebased to `nextday/`. Receipts: Week 1
(22/100) `docs/bootcamp/week-1-receipt.json`, Week 2 (42/100) `docs/bootcamp/week-2-receipt.json`; fix their gaps first. Each change must keep these artefacts true and current:

| Criterion (max)              | What must exist                                                                                                                                         |
| ---------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Problem statement (10)       | README: one named user, the task, a checkable definition of done, why one LLM call isn't enough, 5 examples with expected behaviour incl. one hard case |
| Runs end to end (20)         | One documented command that runs an agent on an example input with minimal setup, plus sample output in the README                                      |
| Framework decision (15)      | `DECISIONS.md`: dated entry, 3 shortlisted options, what 2 spikes tried, trade-offs                                                                     |
| Raw loop (10)                | A committed framework-free loop (model call → tool call → result, max steps) + notes on what was tedious in `DECISIONS.md`                              |
| Tools (10)                   | Each tool's description and error handling documented; a recorded run showing the right tool chosen                                                     |
| Trace (10)                   | Every run emits a trace: model calls, tool calls, results, tokens and latency per step                                                                  |
| Golden set (15)              | 10–15 eval cases derived from the README examples, with a pass/fail runner                                                                              |
| Architecture reflection (10) | Dated `DECISIONS.md` reflection: concrete things the framework made easy and what got in the way                                                        |

Rules: record decisions in `DECISIONS.md` with dates as they're made; when adding an agent or tool, add
its eval cases and update the README examples; keep sample outputs real (from an actual run), never invented.
