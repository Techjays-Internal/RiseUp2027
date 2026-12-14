# Week 2 follow-up (post-score 96/100). Working file, untracked.

Gaps from the review, one change each:
1. Raw loop retries in the trace: own retry wrapper (capped exponential backoff, transient errors only), `retry` events like Pydantic AI.
2. Eval output: pass rate by category (attack, benign, injection, protected IP, big window, low-and-slow, multi-campaign).
3. Real-model probes (evals/stress_run.py): tiny cost cap fires; a tool that fails once, model recovers. Both engines.
4. Cost breakdown: evals/cost_report.py reads result files + traces -> README table.
5. DECISIONS: failure table (category, count, fix) and rows for the above.
Out of scope: held-out split (Week 3), raw-loop cost gap.
