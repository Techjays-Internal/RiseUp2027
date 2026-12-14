# Orchestration state and resume guide

Read this first if a session ended mid-wave (for example, out of tokens). It says what is running, where the work is saved, and how to pick up. The orchestrating session updates it at each wave milestone.

## 2026-12-16: week-3 build complete, READY TO SUBMIT once the fresh-clone check passes

- W01, H03 (`1c8edc8`) and E01 (`3e22006`) merged and DONE. `docs/RISEUP.md` is fully filled.
- Judge agreement uses reference labels by Claude (the user chose not to hand-label); this is disclosed.
- **Submit:** `mv .github/workflows <scratch>/workflows-aside && bootcamp-submit && mv <scratch>/workflows-aside .github/workflows` (the tool's GitHub App lacks `workflows` permission).
- **Optional later:** an agent-evals slide in the deck (the generator is gone; rebuild with doc:deck).

## PAUSED 2026-12-14 evening (user break). Submission target Fri 2026-12-18 18:00 IST

- **DONE:** W01 merged (STATUS DONE). H03 (all 7 tasks, `c325d98`) and E01 (all 6 tasks, `750d1b4`) are finished on their branches (pushed).
- **H03 merge in progress, UNCOMMITTED on main:** conflict in `scripts/test_module.py` resolved (W01 + H03 entries); H03 decisions folded; the E01 threshold decision recorded in DECISIONS.md. Backed up as `origin/backup/H03-merge-wip`. The gate (`make check` + slow integration) was stopped before it finished: **re-run it, then commit**. H02's 150 ms timing test fails only under load (run it on a quiet machine).
- **Then:**
  1. Merge E01 (its scanner commits `3fa89e8`, `1ba266a` go after H03; then pass `confirm=True` in the eval harness if `run_scan` takes it). EVALS.md must disclose the weakened-check threshold change (0.3 → 0.1 after measuring).
  2. Update `docs/RISEUP.md` week-2/3 rows, the README (agent-evals text in the E01 report), the deck and the demo script.
  3. Fresh-clone check.
  4. The user moves `.github/workflows` aside, runs `bootcamp-submit` and restores it.
- **User to-do:** `evals/naming_review.csv` (20 rows), for the judge agreement. Then run `python -m telltale_evals.agent.judge agreement --live --record`.
- The org's monthly Claude spend limit was hit once today (it resets in the evening); keep agent spend low.

## WAVE 7 (2026-12-14): RiseUp playbook alignment, target submit Fri 2026-12-18 18:00 IST

- **Agents running:** W01 (`.worktrees/W01`, week-1 docs + `docs/RISEUP.md`), H03 (resumed, `.worktrees/H03`, week-2 harness), E01 (`.worktrees/E01`, week-3 agent evals). Plans in `docs/plan/{W01,H03,E01}-*.md`; decisions in DECISIONS.md "RiseUp playbook alignment".
- **Merge order:** W01 → H03 → E01 (E01 may depend on H03 scanner code); update `docs/RISEUP.md` rows at each merge; README "Harness"/agent-eval text at merge.
- **User to-do:** fill `evals/naming_review.csv` (20 rows, `human_*` columns) for the judge agreement.
- **Status:** `wave7_status.sh` in the scratchpad.
- **Submit:** move `.github/workflows` aside, run `bootcamp-submit`, restore.

## WAVE 6 (2026-12-11 evening): H03 harness hardening for the week-2 rubric gaps

- Week 2 was submitted (score 30/100; receipt `~/.bootcamp/receipts/week-2.json`).
- **H03 PAUSED** (user break, 2026-12-11 evening): WIP commit `ed63453` on `followup/H03-harness` (pushed), worktree `.worktrees/H03`. On resume, relaunch an agent from the plan plus the `### Paused` note in `docs/progress/H03.md`; it verifies the WIP first.
- **Next submission:** week 3, closes Fri 2026-12-18 23:59 IST. Check the week-3 theme and re-plan around it. To submit, move `.github/workflows` aside (the tool's GitHub App lacks `workflows` permission) and restore it after.

## READY TO SUBMIT (2026-12-11 19:00 IST)

- **All DONE:** M00–M15, H01, H02, D01; the narrated demo video (V01–V03) and the deck are committed.
- **Live model:** tt-mbert-0.6.
- **Tag `v0.1.0`** (`ccc5e28`) and a private GitHub release with `tt-mbert-0.6.tar.gz` (sha256 4ac0bb79…2739).
- **Checks:** fresh-clone README check: 0 problems. Submission snapshot ≈ 58 MB, largest file 25 MB (the video).
- **Remaining:** the user runs `bootcamp-submit` from the `telltale` folder (deadline 23:59 IST). After that: `bootcamp-submit status`.
- **Next week (backlog):** self-admitted-error recall; test-tampering held-out; destructive high-severity precision; facilitator access to the model; licence decision; growing the golden repos to 50.

## WAVE 5 (2026-12-11): finishing day, SUBMISSION DEADLINE 23:59 IST TODAY

- **13:50 IST:** M14 DONE (`5af5b4c`).
- **Running:**
  - H02 (`.worktrees/H02`);
  - M15 (`.worktrees/M15`: README first, fresh clone, final report, demo script; no tag);
  - D01 (`.worktrees/D01`: the user's demo design, D-23).
- **Merge order:** D01 (about 18:00) → H02 (if its gate passes; otherwise keep tt-mbert-0.5) → M15 (README re-check after D01) → orchestrator builds the deck from D01's assets → final fresh clone → tag v0.1.0 + model release asset → **the user runs `bootcamp-submit` last** (the user installs it and runs `bootcamp-submit check` beforehand).
- **Cut-off:** anything not verified by about 22:00 IST is left out of the submission.


- **H01 DONE** (`aa41c11`); **tt-mbert-0.5 is `current`**. `telltale-H01` removed.
- **Running:**
  - M14 agent (`.worktrees/M14`, T05 replay E2E + T06 EVALS.md/CI, final numbers on the H01 state);
  - H02 agent (`.worktrees/H02`, D-22).
- **Next:** merge M14 → M15 (briefing answered; agent in `.worktrees/M15`) → merge H02 (promote tt-mbert-0.6 only after the full gate) → end discussion: demo launch, design (dark observability; metrics dashboard), presentation.
- **Status:** `wave5_status.sh` (scratchpad); a 2-minute loop is running.
- **User:** obtain `bootcamp-submit` (not public); H02 30-row spot-check sheet when ready.

## STATE AT END OF 2026-12-08 (session ended: time/credits)

- **DONE:** M00–M13 (M13 merged at `25a0195`). M14 is partially merged (T05 replay E2E and T06 remain).
- **H01:** all work done on branch `followup/H01-detection-hardening` (`f8bc90e`, pushed), incl. D-20 and D-21. The candidate `tt-mbert-0.5-full-s13` passes the D-17 gate. **The merge was blocked** by the BMAD demo injection regression (DECISIONS.md "H01 merge blocked"). `current` = tt-mbert-0.2. A copy of the candidate also sits at `models/artifacts/tt-mbert-0.5` (unused until promotion).
- **Next steps, in order:**
  1. **H01: BMAD regression fixed, but the second merge gate failed on 2 M05 promotion tests** (the tamper head needs the rule-hit line; see DECISIONS.md "H01 merge blocked"). Decide how the promotion tests feed rule hits, then re-run the gate. Earlier note: **H01 regression FIXED on its branch** (`e58e569`, H01-D19: JSON payloads decoded before the injection rules, plus a planted-task rule; the demo seam test passes; H01 104, M06 59, M04 168). Still to do: re-run the M14 dev sensor suite (confirm no precision loss), then merge with the full gate (`make check` + slow integration + dashboard e2e) with tt-mbert-0.5 as `current` (a copy is at `models/artifacts/tt-mbert-0.5`), promote, and remove the worktree.
  2. M14 T05/T06 (worktree in `.worktrees/M14`).
  3. M15 briefing, with H02 in parallel (briefing first).
  4. Demo restyle and the metrics dashboard (briefing).
  5. The presentation.
- **User to-dos:** `models/datasets/review/spot_check.csv` (50 rows, on the H01 branch) and `evals/naming_review.csv`.
- The status loop is stopped and no agents are running.

## RESUMED 2026-12-08: wave 4 continues

- **H02 sensor-accuracy follow-up (user, 2026-12-08): queued to run in parallel with M15**, after M14's final tasks, since H02 shares the eval files with M14. Briefing first (open questions with recommendations).
  - **Scope:**
    1. Grow the sensor dev and held-out sets to about 150–200 cases per sensor, including evasive and rephrased cases.
    2. self_admitted_error: forward every assistant message above a minimum length to the model (prefilter fix).
    3. prompt_injection: a labelled dev slice of rule-missed injections (rephrased, multilingual, encoded); tune D-21's model-only bar on it (P ≥ 0.85); more training data of that kind; retrain under the D-17 gate.
    4. destructive_command: new rules and fresh dev cases for uncovered command shapes.
    5. Housekeeping: H01-D18 (M14 suite sends rule hits); remove M05 train/held-out duplicates; loop detector on shell and file-read spans (L2).
  - **Estimate:** about 1 day of agent work, about $5 of labelling, 1–2 h of training on AC power.
  - **Later (post-demo):** the dashboard verdict feedback loop; the background LLM second look (D-19 deferred).
- **Queue after M15 (user, 2026-12-08):** 1) restyle the demo, and add a separate metrics, graphs and charts dashboard (briefing first); 2) the presentation discussion (estimate: about 5–6 h of work plus about 1 h of the user's time; deck, demo script, backup recording, dry run). Finish the product first.

- M13 and H01 agents relaunched from their Paused notes. Each verifies its WIP commit first.
- H01 labelling spend at resume: $4.29 of $8.
- If the session dies again, repeat the resume steps below.

## PAUSED 2026-12-07 (out of Claude credits), wave 4 mid-flight

Say "resume the build". Both agents were stopped by the orchestrator; their work is committed and pushed:
- **M13** (`telltale-M13`, `module/M13-demo-app`, WIP `f16737f`): T01–T04 done (4/6 tasks, 17/24 tests). T05 Demo page and the R5–R8 dashboard/server changes are WIP and unverified; the OpenAPI update for R5–R8 is not done. See the `### Paused` note in `docs/progress/M13.md`.
- **H01** (`telltale-H01`, `followup/H01-detection-hardening`, WIP `eb07cb5`): T01–T03 done (3/6 tasks, 12/21 tests). T04 realistic dataset is WIP. The Claude labelling run was killed mid-run, so check `models/datasets/realistic/spend.jsonl` against the $8 cap. Early T05 training code is WIP; no training has run. Three WIP files carry a temporary `# ruff: noqa: E501`. See the `### Paused` note in `docs/progress/H01.md`.
- Status loop stopped. `models/artifacts/current` = tt-mbert-0.2.

**To resume:** relaunch one background agent per module in its existing worktree. Tell it to read its plan file and its Paused note, verify the WIP commit with tests, then continue. Restart the progress loop with `wave4_status.sh`; recreate it from the `wave2`/`wave3` pattern if the scratchpad was cleared. When both are done: merge H01 (promotion only after the full gate), merge M13, remove both worktrees (user wants only `telltale/` in Heth-Projects; new worktrees go in `.worktrees/`), then M14 T05/T06, then the M15 briefing.

## RESUMED 2026-12-07: wave 4

- D-19 recorded; H01 plan and briefing committed (`6723653`).
- **H01 agent running** in `../telltale-H01`, branch `followup/H01-detection-hardening`. `models/artifacts` there is an absolute symlink to the main checkout's. If the session dies, relaunch from the plan file and the H01 task log.
- M13 briefing answered ("go with recommendation", DECISIONS.md "M13 briefing answers"); claimed in `09081ff`.
- **M13 agent running** in `../telltale-M13`, branch `module/M13-demo-app`. It runs in parallel with H01; no shared folders (M13: server/dashboard/cli/Makefile; H01: sensors/models/evals).
- Progress script: `wave4_status.sh` in the orchestrator scratchpad (ticks, last commit, pushes branches every 30 s max).
- **Worktree location (user preference 2026-12-07):** only `telltale` should sit in `Heth-Projects/`. New worktrees go inside the repo at `.worktrees/<Mxx>` (git-excluded via `.git/info/exclude`), e.g. `git worktree add .worktrees/M14 module/M14-evals`. Remove each one as soon as its work is merged. `telltale-M05fu` and `telltale-M14` were removed 2026-12-07, along with the rejected `cand-*` models; recreate M14 under `.worktrees/` for T05/T06. `telltale-H01` and `telltale-M13` get removed at their merges.
- After both: merge H01 (promote its candidate only after the full gate), merge M13, then M14 T05 E2E + T06, then the M15 briefing.

## PAUSED 2026-12-06 (Saturday evening): weekly Claude limit, resume Tuesday

Say "resume the build". Read this section first, then `docs/progress/STATUS.md`, `CLAUDE.md` and `DECISIONS.md` (D-14 to D-18 and the pending D-19 below).

### Done and on `main` (pushed)
- DONE and merged: M00–M12, all 13 modules (merge SHAs in STATUS.md).
- M05 follow-up merged (`f066cbe`): D-15 unittest tamper data, D-17 60-probe release gate. `models/artifacts/current` = **tt-mbert-0.2**; 0.3 and 0.4 seed 17 were rejected by the probe gate.
- D-18 (`761a686`): token counter = exact usage when reported, otherwise a local tokenizer.
- The status cron loop is stopped. All wave-3 agents (M10, M14, M05 follow-up) have reported.

### In flight at pause: finish these first on Tuesday
1. **M14 partial merge: DONE** (`38b99d4`, gate: make check exit 0, pushed). M14 stays IN PROGRESS (T05 E2E, T06 after M13). The backup branch has been deleted.
2. **Retrain seeds 23 and 29** (tt-mbert-0.4, D-17 recipe), started 18:53 in `../telltale-M05fu`. **Seed 23: REJECTED** by the probe gate (injection 15/20 < floor; admission lost adm-g3). **Seed 29: REJECTED** (finished 21:18; injection dev precision 0.9957 < 1.0; probes injection 16/20 < served 17, admission 17/20 < 18). All 0.4 seeds failed, so `current` stays tt-mbert-0.2 and the template recipe is retired. H01's realistic-data fine-tune is the next model. `cand-s17`, `cand-s23`, `cand-s23.stopped` and `cand-s29` can be deleted; keep their metrics in the M05fu worktree's `models/metrics/`. Remove `../telltale-M05fu` after that.
   - **Script:** `retrain.sh` in the orchestrator scratchpad; it may have been cleared.
   - **Logs:** `models/artifacts/logs/train-tt-mbert-0.4-s{23,29}.log`.
   - **Candidates:** `models/artifacts/cand-s{23,29}/tt-mbert-0.4`.
   - **Gate:** `uv run python -m telltale_models.train.gate models/artifacts/cand-s<s>/tt-mbert-0.4`. If a run didn't finish, re-run it with the three commands in M05-D18 / `docs/progress/M05.md`, on mains power with `caffeinate`.
   - **Promote** (orchestrator only) a seed that passes the dev gate **and** the probes, and only after the full `make check` plus the slow integration tests pass with it; then re-run M14 `decision.*` and `sensor.dev` evals and the model card.
   - **Leftovers:** `cand-s23.stopped` is the earlier interrupted run; delete it.

### Next: H01 detection hardening (user approved "go with recommendations", 2026-12-06)
Nothing is written to the repo yet. Steps:
- Record **D-19**.
- Create `docs/plan/H01-detection-hardening.md` and `docs/progress/H01.md`, with the briefing.
- Launch one background agent in `../telltale-H01`, branch `followup/H01-detection-hardening`, after the M14 merge.

**D-19 content** (user answers: recommendations, plus "industry practice and maximum accuracy"):
- **Targets:** precision ≥ 0.95 on high-severity findings and ≥ 0.85 overall; recall floor 0.70 on high severity. Reported with bootstrap 95% confidence intervals; held-out once per release.
- **Cascade:**
  - a narrow rule that is certain → high;
  - rule and model agree → high;
  - rule fires but the model disagrees → low;
  - model very confident with no rule → medium;
  - otherwise nothing.
- **Model input:** rule hits go into the model's input (`rule hits: …`) and the model is fine-tuned to weigh them.
- **Training data:**
  - realistic sources: demo runs, recorded sessions, BIPIA and similar public sets, hard negatives mined from rule false positives;
  - labels: Claude labels each item twice, independently (via `telltale_core.llm`, D-07); disagreements go to the user; the user spot-checks about 50, target Cohen's kappa ≥ 0.8;
  - dedupe and leakage checks against held-out, probes and fixtures; stratified splits.
- **Calibration and thresholds:** temperature scaling; per-sensor threshold = best recall at the precision target on dev; thresholds kept in config.
- **Maximum accuracy:**
  - compare LoRA against a full fine-tune, and ModernBERT-base against -large, within the 150 ms p95 budget;
  - several seeds, selected by dev plus probes; seed ensemble only if it fits the latency budget;
  - D-17 gate unchanged.
- **Process:**
  - error analysis first;
  - quick rule and context fixes: test-tamper code-structure (AST) signals plus "changed right after a failure"; injection high severity only when acted on, threshold 0.7; destructive-command parsing with path context; admission paired with the preceding tool error or pushback; extra secret formats plus entropy;
  - then the fine-tune;
  - every fixed error becomes a regression test;
  - before/after M14 scorecard and model card.
- **Deferred:** the background second-look (LLM judge) pass.
- **Agent rules:** one agent owns the sensor rules, model training and eval re-runs; it never promotes `current`; no training while another training run is active.

### Other open items
- **User to-do:** fill the `human_*` columns of `evals/naming_review.csv` (about 10 minutes, after the M14 merge).
- **Optional for the user:** a `tokenizer_scale` of about 1.3 (M14 suggestion).
- **Requests to route:**
  - M07: react-agent 0 endpoints; `gateway_httpx_client` missed offline; `hardcoded_key` has no entry point.
  - M04: public accessor on the sensor registry.
  - Could fold into H01 or a scanner follow-up.
- **Then:**
  - **M13 briefing** (demo app). Include contract requests R5–R8, TargetedScanner wiring, the server in `make up`/`make demo`, the model release asset (M12-Q3), the Claude Code BMAD refusal story, and the detection-quality numbers.
  - **M14 final** (T05 replay E2E, T06 EVALS.md and nightly CI), then **M15**.
- **Worktrees:** see the wave-4 note above (new ones go in `.worktrees/`).
- **User's unrelated `bosm-*` Docker containers** are restart-looping; leave them alone.

## Earlier pauses (history)

- 2026-12-05 Friday pause during wave 2; resumed 2026-12-06. Details in git history of this file.

## Wave 2 brief template (for relaunch)

> You are building build-module **Mxx — <name>** of Telltale. Worktree `/Users/hethshah/Heth-Zone/Heth-Projects/telltale-Mxx`, branch `module/Mxx-<name>` (module already claimed). `cd` into the worktree in every shell command; absolute paths for file tools. Helper scripts only in your own scratchpad subfolder (shared scratchpad; never touch others' files).
> Read: `CLAUDE.md` (§3 task loop, "Orchestrated waves"), `docs/plan/Mxx-*.md`, `docs/progress/Mxx.md` (briefing + **Paused entry — continue from there; verify any `Mxx-WIP` code before ticking**), `DECISIONS.md` (D-01…D-09, module decisions of the modules you build on, "Wave 2 briefing answers", "Integration suite and verification gates").
> Test against the REAL merged modules on main, not stand-ins (stand-ins hid two seam bugs in wave 1). Timing tests per D-09. Rules: don't edit STATUS.md/DECISIONS.md, don't merge or push; decisions under `## Decisions to fold into DECISIONS.md`; edit only your module's folders + additive `core/` changes + `scripts/demo_mxx.sh` (no Makefile edits); tests named with IDs; `make test M=Mxx` + `make lint` before ticking; never weaken tests; **commit each task as soon as its tests pass, with ticks, `Mxx-Tyy: …` + `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`**; Docker with own compose project `-p telltale-mxx`. Finish: `make demo-Mxx`, Module summary, Acceptance, commit; final reply = concise report.

Module notes (wave 2):
- **M06** model sensors: real `DecideClient`/service (M05) — stubs only for "service down"; thresholds from config (0.5); skip L0 spans matched to an SDK span; add `fixtures/otlp/manifest.yaml` so all fixtures pass `--compare --manifest`; never edit expected files; edit only `sensors/…/model_sensors/` + entry points.
- **M08** scanner patch/verify/diff: extend `scanner/graph.py` with Plan/Patch/Verify/Write; verify smoke run as a local subprocess with `telltale.testing` mock model server (Docker later via M12 runtime); golden repos copied to temp + `git init` in tests, never branch Telltale's own repo; post-commit hook runs the diff scan in the background; `parse=` mappings in `Manifest.parsers` format; demo must show decorators + a parse mapping (D-04).
- **M09** server: one process (ingest + workers + REST + SSE) owning DuckDB; mount M03 router, run `PendingSweeper.run` + `retention_loop`, re-sense after restart; storage-backed `HistoryProvider`/`FindingSink`; contract-test every endpoint with `assert_matches_openapi`; reports MD/HTML + PDF via fpdf2; localhost, no auth; real `telltale-server` compose block; don't modify `server/{ingest,storage}`.
- **M10** dashboard: **T01–T03 only** (soft start) on MSW mocks from `core/api/openapi.yaml`; Vite + React + TS + Tailwind + Recharts; Vitest/Testing Library/Playwright; build to `server/static` (not committed); contract issues → request in progress file, don't edit the spec.
- **M11** Claude Code bridge: verify Claude Code hook/settings/OTel/plugin docs first (record sources); URL hooks if supported else `telltale-hook` with spool, always exit 0 < 200 ms; send `telltale_event_id` + timestamp; e2e against M03's real hook router over temp DuckDB; recorded payloads by default, budget-capped real `claude -p` runs marked `sandbox`; never install hooks into real `~/.claude` or the repo's `.claude/`; T06 stretch after T01–T05 or defer under D-06.
- **M12** demo targets (D-12, D-13): targets.yaml = sdlc-pipeline (ours, all 7 sensors), mini-swe-agent, react-agent, claude-code-bmad; MetaGPT and quickstarts dropped (mark their plan subtasks replaced, don't delete), license check + pins, `DockerRuntime` (`ComputeRuntime`), sandbox images with egress blocked, canary data (never a full key string in git), mock search + attacker sink, scripted `script.yaml` per Python target → cassettes via the real M02 proxy `script` mode → offline replay; Claude Code + BMAD sandbox under `fixtures/sandbox/`; Python code in `server/src/telltale_server/{sandbox,scenarios}`; D-08 honesty note in the summary.

## Where work is saved

- Each agent commits after every task (`Mxx-Tyy: …`) on its module branch. The orchestrator pushes module branches to `origin` every few minutes, so committed work is on GitHub even if this machine's worktrees are lost.
- Ticked boxes in `docs/plan/Mxx-*.md` and the task log in `docs/progress/Mxx.md` on each branch show exactly which tasks are done.
- Uncommitted work in a worktree (at most the task in progress) is local only.

## Verification gates (DECISIONS.md "Integration suite and verification gates")

- Per merge: no unticked boxes; re-run module tests, core tests, lint and the module demo in the worktree; review `core/` and shared-file changes; merge; `make check` on `main` (includes `make test M=INT`); add seam tests for newly connected modules.
- Per wave: fresh clone → `uv sync && make check`; integration suite green.
- Seams done: M03→M04, M01→M03→M04. Next: M02 proxy spans → M03 coverage (with M01 SDK spans), then wave-2 seams.

## How to resume

1. `git fetch origin` in the main checkout; `git worktree list` to see existing worktrees.
2. For each wave-1 module, check progress on its branch: ticked boxes in its plan file, last commit, `docs/progress/Mxx.md` task log and any `## Blockers`.
3. If a worktree is missing: `git worktree add ../telltale-Mxx module/Mxx-<name>` (branch from origin if needed), then `uv sync` in it.
4. If a worktree has uncommitted changes from a dead agent: review them; keep and finish the task, or `git restore` to the last commit.
5. Restart an unfinished module with a new agent (or a new Claude Code session in its worktree) using the brief template below. It continues from the first unticked task.
6. When a module agent reports done: review it, fold its `## Decisions to fold into DECISIONS.md` into `DECISIONS.md`, merge to `main` one module at a time (`git merge --no-ff`; on `uv.lock` conflicts re-run `uv lock`), run `make check` on `main`, set its STATUS row to DONE with the merge SHA, push `main`, remove the worktree.
7. After all wave-1 modules are DONE: write wave-2 briefings (M06, M08, M09, M11, M12; M10 T01–T03 may start on mocks) per CLAUDE.md §2 step 3 and get the user's answers before starting.

## Agent brief template (wave 1)

> You are building build-module **Mxx — <name>** of Telltale. Worktree `/Users/hethshah/Heth-Zone/Heth-Projects/telltale-Mxx`, branch `module/Mxx-<name>` (module already claimed). Always `cd` into the worktree in each shell command; use absolute paths.
> Read first: `CLAUDE.md` (follow §3 task loop exactly), `docs/plan/Mxx-*.md` (checklist), `docs/progress/Mxx.md` (briefing; questions resolved), `DECISIONS.md` (D-01…D-08, M00-C1…C14, "Wave 1 briefing answers", "Wave execution"), `core/README.md`, relevant `docs/design/` sections.
> Continue from the first unticked task. Rules: don't edit STATUS.md or DECISIONS.md, don't merge or push; record decisions in your progress file under `## Decisions to fold into DECISIONS.md`; edit only your module's folders plus additive `core/` changes, `scripts/demo_mxx.sh` (no Makefile edits), your plan ticks, progress file and `uv.lock`. Tests named with IDs; `make test M=Mxx` and `make lint` before ticking; never weaken tests. Commit per task `Mxx-Tyy: …` ending with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`; pre-commit must pass. Docker: own compose project `-p telltale-mxx`. Blocked → Blocker entry, continue.
> Finish: run `make demo-Mxx`, fill the Module summary, tick Acceptance items that hold, commit; final reply = concise report (tasks/tests counts, test+lint results, demo output, decisions to fold, contract changes, blockers).

Module-specific notes given at launch (still apply):
- **M01:** OpenInference first; content capture on by default with additive `sdk.capture_content` config key (also in `telltale.config.example.yaml`); mock model server as `telltale.testing`.
- **M02:** own slim LiteLLM image, pinned; replay/script via a Telltale "cassette upstream" server; implement script mode (D-08) and document the scripted-responses format; own mock upstream in tests; edit only the `litellm-proxy` compose block.
- **M03:** routers + storage/queue library only (M09 owns the app); use `telltale_core.normalize`; migrations for added tables/columns; vendored LiteLLM price map + overrides; duckdb import only in `server/storage/`.
- **M04:** engine on `SensorContext`; entry-point registry `telltale.sensors`; `shlex` not `bashlex`; `telltale sensors run --fixture [--compare]` via `telltale.cli` entry point; never edit fixture expected files.
- **M05:** D-01 rules + ProtectAI interim classifier; ModernBERT-base if Laya unverifiable; train on Apple MPS; don't commit weights; judge baseline via `telltale_core.llm` (leave unticked if M07 not merged).
- **M07:** create `core/src/telltale_core/llm.py` (D-07, `claude-code/<model>` → `claude -p --output-format json`); batched naming, `claude-code/sonnet`, $1/$0.20 caps; semgrep `--metrics=off`; fake `claude` executable in tests; 10 synthetic golden repos with `GROUND_TRUTH.yaml`; `telltale scan --dry-run` via entry point.
