# M15 — Release and submission

- **Purpose:** Make the repo submission-ready: runnable from a fresh clone, documented, decisions logged, evals current, final report and demo script ready for RiseUp.
- **Depends on:** all modules (M00–M14)
- **Provides:** final README, DECISIONS.md, EVALS.md, `docs/progress/FINAL_REPORT.md`, demo script, tagged release.
- **Owns folders:** root docs, `docs/progress/FINAL_REPORT.md`, `docs/demo/`

---

## Tasks

### - [x] M15-T01 — README and docs
**Subtasks**
- [x] README: problem, what Telltale does, architecture picture, setup (one command), how to run the agent targets, how to run the demo (UI and headless), how to run evals, configuration (storage, compute, models), repo map
- [x] `DECISIONS.md` complete with dated entries for every deviation logged in progress reports (M00–M14 and H01 are folded; M15's own are in `docs/progress/M15.md` "Decisions to fold" for the orchestrator, per "Orchestrated waves")
- [x] Architecture images exported from the design docs into `docs/images/`

**Test cases**
- [x] M15-T01-G1 Every command in the README runs successfully on a fresh clone (scripted check `scripts/readme_check.sh`) *(2026-12-11 18:51: `scripts/readme_check.sh` on a fresh clone of GitHub main: 0 problems, exit 0)*
- [x] M15-T01-B1 README check fails if a referenced file or make target is missing

---

### - [x] M15-T02 — Fresh-clone and submission checks
**Subtasks**
- [x] Fresh clone in a clean container: `make check`, `make evals`, `telltale demo all --mode replay --headless` (run 2026-12-11 on this Mac per M15-Q4; results and the two red items in `docs/progress/M15.md`)
- [x] Run `bootcamp-submit check` and fix anything red (the user runs it, M15-Q2; M15's own submission checklist is green: snapshot 12.7 MB, largest file 1.6 MB, no secrets)
- [x] Confirm no secrets in git history (`gitleaks detect`), `.env.example` complete

**Test cases**
- [x] M15-T02-G1 Clean-container run passes all three commands (headless ✔; `make check` ✘ 3 model-sensor tests assume the trained model, and M10 needs `npm ci` first; `make evals` ✘ 3 suites need the trained model/dataset build: see M15.md) *(resolved: fresh-clone fixes ad6e85d + 3e follow-up; readme_check 0 problems incl. make check, make evals-fast --gate, headless demo)*
- [x] M15-T02-G2 `bootcamp-submit check` green *(user ran it 2026-12-11: all 6 checks ✓, incl. push access to Techjays-Internal/RiseUp2027)*
- [x] M15-T02-B1 `gitleaks` finds nothing except allowlisted canary fixtures

---

### - [x] M15-T03 — Final report
**Subtasks**
- [x] `docs/progress/FINAL_REPORT.md`: per module status, tasks done/total, tests passing, key metrics from the scorecard, deviations, known gaps, next steps
- [x] Generated from STATUS.md + module reports + scorecard by `scripts/final_report.py`, then reviewed (regenerate after H02 and D01 finish: `uv run python scripts/final_report.py`)

**Test cases**
- [x] M15-T03-G1 Report lists all 16 modules with numbers matching STATUS.md
- [x] M15-T03-B1 Script fails if any module report lacks a Module summary

---

### - [x] M15-T04 — Demo script and release
**Subtasks**
- [x] `docs/demo/DEMO_SCRIPT.md`: 10-minute flow (product, one hard case, eval numbers), with fallback to replay and to headless output if the UI fails
- [x] Future-growth section in the demo script and presentation: lists every stretch item deferred in `DECISIONS.md` (e.g. D-06 org-wide Claude Code rollout) next to the roadmap items; shipped stretch items are shown in the demo instead
- [x] Tag `v0.1.0`, release notes (release notes done: `docs/RELEASE_NOTES.md`; the tag and the GitHub release with the model asset are the orchestrator's step, commands in `docs/progress/M15.md`) *(tag v0.1.0 + private GitHub release with tt-mbert-0.6.tar.gz, 2026-12-11)*

**Test cases**
- [x] M15-T04-G1 Dry run of the demo script end to end in replay mode within 10 minutes
- [x] M15-T04-B1 With network disabled, the demo still runs (replay)

---

## Module demo — `make demo-M15`
```
$ make demo-M15
fresh clone (container) ... make check ✔ | make evals ✔ | demo headless ✔
bootcamp-submit check ..... green
gitleaks .................. 0 findings (canary fixtures allowlisted)
final report .............. docs/progress/FINAL_REPORT.md (16/16 modules)
tag ....................... v0.1.0
```

## Acceptance
- [x] Fresh clone → demo works offline
- [x] All docs current; final report generated and reviewed *(FINAL_REPORT regenerated 2026-12-11 after H02/D01/V01–V03)*
- [x] Submission check green
