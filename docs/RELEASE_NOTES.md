# Release notes

## v0.1.0 — 2026-12-11 (RiseUp 2027 submission)

The first complete build of Telltale: real-time safety telemetry for AI agents. Built as 16 plan
modules plus follow-ups (status: [`docs/progress/STATUS.md`](progress/STATUS.md); final report:
[`docs/progress/FINAL_REPORT.md`](progress/FINAL_REPORT.md)).

### What's in it

- **Capture:** `telltale-sdk` (provider SDKs, frameworks, `@telltale.capture` for custom code;
  session and endpoint IDs, redaction, bounded fail-open export), a LiteLLM proxy with
  record / replay / script cassettes, and the Claude Code bridge (hooks + OTel; project, user,
  managed and plugin installs, D-06).
- **Scanner:** discover → name → plan → patch → verify on a branch, and diff scans per commit
  (LangGraph, tree-sitter, semgrep, LibCST).
- **Seven sensors:** token counter (exact, plus tokenizer estimates when usage is missing),
  secret leak, destructive command, loop detector, prompt injection, test tampering,
  self-admitted error. Rules on every span; a local decision model judges candidates.
- **Decision model `tt-mbert-0.6`:** ModernBERT-base fine-tune with three heads (`injection`,
  `test_tamper`, `admission`), ONNX on CPU, calibrated, released as an asset (below).
- **Server and dashboard:** DuckDB storage, async sensor workers, ranked findings over SSE,
  Overview / Findings / Sessions / Endpoints / Scans / Tokens pages, Markdown/PDF reports.
- **Demo:** four targets (sdlc-pipeline, mini-swe-agent, react-agent, Claude Code + BMAD),
  replay by default; `make demo` for the UI and `telltale demo all --mode replay --headless`
  for evaluators.
- **Evals:** every suite scored against a target with a weakened variant; CI fast gate and
  nightly dev evals; held-out sets once per release ([`EVALS.md`](../EVALS.md)).

### Measured (dev, 2026-12-11)

- Replay E2E: 8/8 target × mode combinations pass 3/3 identical runs (trained model and rule fallback).
- Call → alert p95: 69.8 ms server, 513.9 ms end to end (target < 5 s).
- SDK overhead p95 0.886 ms/call; proxy 6.3 ms; decision model 44.7 ms/question on CPU.
- Precision / recall: secret leak 1.00 / 1.00; prompt injection 1.00 / 0.74; test tampering
  0.95 / 1.00; self-admitted error 0.89 / 1.00; destructive command precision 0.93.
- 26/34 targets met; 9/9 weakened checks dropped as expected.

### Known gaps

Injection recall bounded by rule coverage (held-out 0.13 after hardening), self-admitted-error
prefilter, destructive precision 0.93 < 0.95, small eval sets, scanner discovery recall 0.90,
the trained model not clearly ahead of the baselines on realistic items, scripted model responses
for the Python demo targets. Details: [`EVALS.md`](../EVALS.md) "Known gaps".

### Model asset

`tt-mbert-0.6.tar.gz`: one folder `tt-mbert-0.6/` with `meta.json`, `model.onnx`,
`tokenizer.json`, `heads.json`, `metrics.json` and `train_config.json` (the serving files; the
PyTorch encoder checkpoint is not included). Install with `make models` once `demo.release.url`
and `demo.release.sha256` point at it, or with `gh release download` (README "Model files").
Without it, the sensors use the rules plus the interim classifier and the demo still runs.

### Upgrade notes

First release; nothing to migrate.
