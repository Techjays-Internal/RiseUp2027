# CLAUDE.md — Telltale build instructions for Claude Code

You are building **Telltale**: a safety and telemetry layer for agentic systems. It instruments a target Python agent repo, captures every model and tool call with its session, runs 7 sensors, and shows ranked findings in a local dashboard with a one-click demo app.

Read this file fully before starting any work. These rules apply to every session and every parallel agent.

---

## 1. Read first

| Document | Path | Use |
|---|---|---|
| Plan overview, module graph, waves | `docs/plan/00-overview.md` | Pick what you may work on |
| Module task lists | `docs/plan/Mxx-*.md` | Your checklist; tick as you go |
| Technical design (HLD + LLD) | `docs/design/hld-lld.md` | Component design, schemas, APIs |
| Technical document | `docs/design/technical.md` | Sensors, evals, targets, decisions |
| Business document | `docs/design/business.md` | Context only |
| Progress reports | `docs/progress/` | You update these after every task |

If a design doc conflicts with a task file, the **task file wins**; record the conflict in `DECISIONS.md`.

---

## 2. Choosing work (parallel rules)

1. Open `docs/progress/STATUS.md`.
2. You may start module **Mxx** only if every module in its `Depends on` line is `DONE` in STATUS.md. Soft dependencies (marked *soft*) let you start specific tasks early against mocks; the task says so.
3. **Module briefing (required before any code).** Write a `## Module briefing` section at the top of `docs/progress/Mxx.md` with three parts, and show it to the user:
   1. **What this module is:** a simple, short explanation (3–5 lines, no jargon).
   2. **What we'll have at the end:** concrete outcomes the user can see or run.
   3. **Open questions:** each with options and a **recommended** option and why.

   Wait for the user's answers (or "go with recommendations") before claiming the module. Record each answer as a dated entry in `DECISIONS.md` and mark the question resolved in the briefing. When several modules start in parallel, brief all of them together so the user answers in one pass.
4. Claim the module: set its STATUS row to `IN PROGRESS`, fill `Agent/session` and `Branch`, commit that change alone first.
5. One module per agent. Work on branch `module/Mxx-<short-name>` in its own git worktree:
   ```bash
   git worktree add ../telltale-Mxx -b module/Mxx-<short-name>
   ```
6. Never edit another module's source folders. Shared contracts live in `core/` (owned by M00). If you must change a contract, make the smallest additive change, note it in your progress report under **Contract changes**, and add a line to `DECISIONS.md`.
7. Merge to `main` only when the module is DONE (section 5). Rebase on `main` before merging.

---

### Orchestrated waves (DECISIONS.md "Wave execution")
When an orchestrating session runs a wave as parallel agents, the orchestrator claims modules, updates STATUS.md, edits DECISIONS.md and merges. Module agents keep to their worktree, record decisions in their progress file under `## Decisions to fold into DECISIONS.md`, and never merge or push.

---

## 3. Doing a task (loop for every task)

For each task `Mxx-Tyy` in order (unless the task says it can run in parallel):

1. **Read** the task, its subtasks and its test cases.
2. **Implement** subtasks. Tick each subtask box `- [x]` in the plan file **only after** its code exists.
3. **Write tests** for every listed test case (`G` = good path, `B` = bad path). Add more if you find gaps. Test IDs go in the test name or docstring, e.g. `def test_M01_T03_B2_init_never_raises():`.
4. **Run** the module's tests: `make test M=Mxx` (and `make lint`). All must pass.
5. **Tick** each test-case box only after that test passes.
6. **Tick** the task box only when all its subtasks and tests are ticked.
7. **Report**: append an entry to `docs/progress/Mxx.md` (format in section 6).
8. **Commit**: `Mxx-Tyy: <short summary>` with the plan file, progress file and code in one commit.

Hard rules:
- Never tick a box for code or a test that doesn't exist or doesn't pass.
- Never delete, skip or weaken a test to make it pass. If a test case is wrong, keep it, mark it `- [ ] ~~...~~ (invalid: reason)` and explain in the progress report.
- Never put real secrets anywhere. Use `.env` (gitignored) and keep `.env.example` complete. Test secrets must be **canary** values from `fixtures/canary/` (real formats, fake values).
- Keep Telltale fail-open: nothing in the SDK or bridges may raise into, block, or slow the host agent.
- Python 3.12, `uv`, `ruff`, `pytest`. Type hints on public functions.

---

## 4. If blocked

- Write a **Blocker** entry in `docs/progress/Mxx.md` (what, why, what you tried, what you need).
- Set the STATUS row to `BLOCKED` with a one-line reason.
- Move to another task in the same module that isn't blocked; if none, stop.
- Don't guess on product decisions (demo target choice, model choice, thresholds outside the stated range). Choose the documented default and record it.

---

## 5. Finishing a module

A module is **DONE** when:
1. Every task, subtask and test case box in `docs/plan/Mxx-*.md` is ticked (or marked invalid with reason).
2. `make test M=Mxx` and `make lint` pass.
3. The module demo runs: `make demo-Mxx`, and its output matches the **Module demo** section of the plan file. Paste the actual output (trimmed) into the module summary.
4. The **Acceptance** checklist in the plan file is ticked.
5. `docs/progress/Mxx.md` has a completed **Module summary**.
6. `docs/progress/STATUS.md` row updated: `DONE`, tasks done/total, tests passing count, merge commit SHA.
7. Branch rebased and merged to `main`; worktree removed.

---

## 6. Progress report format (`docs/progress/Mxx.md`)

Append one entry per task, newest at the bottom:

```markdown
### Mxx-Tyy — <task title>
- Date: YYYY-MM-DD HH:MM
- Status: done | partial | blocked
- Subtasks: 4/4
- Tests: 7 passed, 0 failed (`make test M=Mxx`)
- Test cases covered: Mxx-Tyy-G1, G2, B1, B2, B3 (+ extra: <names>)
- Files: path/one.py, path/two.py
- Decisions / deviations: <none | what and why>
- Contract changes: <none | what changed in core/>
- Issues / follow-ups: <none | list>
- Commit: <sha>
```

When the module is done, fill the **Module summary** block at the top of the file (template already there).

---

## 7. Everything is configurable

- All settings come from `core.config` (`telltale.config.yaml` → env `TELLTALE__SECTION__KEY` → CLI flags). No hardcoded hosts, ports, paths, model names or thresholds anywhere else.
- Storage, queue and compute (sandbox/job runtime) are used only through the `StorageBackend`, `QueueBackend` and `ComputeRuntime` interfaces in `core`. Demo implementations: DuckDB, asyncio, Docker.
- Every model is a config value: `models.scanner`, `models.judge`, `models.decision` (path, adapter, device, thresholds), `models.targets`, `claude_code.model`.
- The demo runs Claude Code in **headless mode** (`claude -p`, `claude_code.mode: headless`); interactive mode is a config switch.
- A test that changes a backend or model must do it through config, never by editing code.

---

## 8. Conventions

- Repo layout: see `docs/plan/00-overview.md` section 4. Don't invent new top-level folders without a DECISIONS entry.
- Every package has `tests/` with `unit/` and, where relevant, `integration/`.
- Make targets: `make test M=Mxx`, `make lint`, `make demo-Mxx`, `make evals`, `make demo` (full), `make up` / `make down` (docker compose).
- Logging: structured (`structlog`), no secrets in logs.
- Every LLM call Telltale itself makes (scanner naming, offline judge, synthetic data) goes through the model adapter `telltale_core.llm` (Claude Code headless for `claude-code/<model>`, otherwise LiteLLM) and is traced with the Telltale SDK (Telltale traces itself). See DECISIONS.md D-07.
- `DECISIONS.md`: dated entries — decision, reason, alternatives.
- Keep the README runnable from a fresh clone at all times on `main`.
