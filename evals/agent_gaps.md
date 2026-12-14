### Agent evals: known gaps (honest)

- **Judge agreement is pending the user's labels.** The naming judge (rubric v1) is not yet
  checked against human scores; until `evals/naming_review.csv` is filled, the naming numbers
  are the judge's opinion only.
- **Held-out is lower than dev on discovery and coverage** (recall 0.872 vs 0.949 on dev with
  the same agent before C2; coverage 0.872 vs 0.924). Held-out misses: a model call through a
  client kept by a factory (`e01_client_factory`, `ChatService.reply`), CrewAI's
  `crew.kickoff()` (`e01_crewai_tools`), an in-house HTTP gateway the LLM fallback did not flag
  (`gateway_httpx_client`, so nothing was instrumented), and a handoff method
  (`multi_file_handoff`). Dev misses left: `functools.partial` (`e01_decorator_registry`),
  `pydantic_ai`'s `run_sync`, and one false `<module>` LLM endpoint (LangGraph ToolNode).
- **Library repos without an entry point need `--entry`** (M08 design, tested by M08-T01-B2):
  6 of 39 dev cases and 2 of 15 held-out cases stop at the planner; the harness re-runs once with
  the scanner's suggested candidate, as a user would, which repeats the naming call (the
  trajectory check counts it as a wasted step: 0.85 of runs pass). `original/hardcoded_key` has
  no candidate and is never instrumented. Not changed in E01: it is a tested product decision.
- **C2 is measured offline only.** The $8 budget did not allow a live dev re-run after C2;
  its effect (recall 0.929 → 0.960, coverage 0.924 → 0.957) is measured with rule names against
  the offline reference. The "final dev" column is the live run after C1b (before C2). The
  held-out run uses the final agent (C1b + C2).
- **Latency went up after C1b** (mean 11.9 → 15.3 s per case, p95 19.5 → 32.9 s): the naming
  call takes ~1.7 s longer per case; the rest is machine load (other agents' test runs, load
  average ≈ 11; verify, which C1b does not touch, took ~1 s longer). Wall time is reported, not
  gated.
- **Synthetic data:** 52 of 54 cases are synthetic (written for Telltale, or drafted by Claude
  and reviewed). The held-out set is small (15): one case moves a rate by about 7 points.
- **Variance:** 3 runs; discovery, safety and coverage did not vary at all (rules are
  deterministic and the naming model does not change which endpoints exist), naming varied by
  ≤ 0.08 on the judge scales.
- **Weakened variants for discovery and planning run offline** (rules-only naming, against an
  offline reference run); the naming variant is judged against the live baseline. The rules-only
  names score only 0.19 below Claude's on accuracy: these repos mostly have well-named functions.
  The `small_model` (haiku) and `skip_verify` variants are registered but not run (budget).
