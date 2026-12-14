## Known gaps (honest)

- **Prompt-injection recall is limited by rule coverage.** After detection hardening (H01) an
  injection finding needs a rule hit that the decision model confirms, so precision is 1.00 on
  dev but recall is bounded by the rule lists: dev recall 1.00 → 0.74 (below the 0.80 target),
  and the one logged held-out run after H01 gave recall 0.13 (BIPIA items mostly use phrasings
  no rule covers). D-21 turned on a model-only tier (the model alone raises a medium finding at
  calibrated score ≥ 0.9); it changes nothing on dev, and its held-out effect (the candidate
  model alone reached R 0.87 / P 0.62) is measured at the next release's held-out run.
- **Self-admitted error depends on a prefilter.** The sensor only asks the model about
  responses that pass a phrase prefilter; admissions without those phrases are missed by
  construction: dev recall 1.00, but held-out recall only 0.25 → 0.42 after H01 (high-severity
  recall 0.20).
- **Destructive-command coverage.** The rules cover the common destructive shell and git
  forms: dev precision 0.93 (target 0.95, inside the CI tolerance), recall 1.00; held-out
  precision/recall 0.85 after H01. Forms outside the lists (some `find -delete`, cloud CLI
  deletes) are missed, and force-pushes to feature branches remain a false-positive source.
- **Small eval sets, wide confidence intervals.** Most sensor sets have 20–55 dev cases and
  10–25 held-out cases per sensor; the bootstrap 95% intervals in the tables are often
  ± 0.15–0.30, so differences of a few points are not significant.
- **M05 train / held-out duplicates.** M05's templated dataset has near-duplicate items across
  its train and held-out splits; its own held-out numbers (0.98–1.00) are optimistic. M14's
  realistic sets (the items the sensors actually send) are the numbers to trust.
- **The M14 decision suite does not send rule hits (H01-D18).** H01's models take the
  sensors' rule hits as input (D-19). `decision.dev`'s "m05" rows are M05 dataset items sent
  without rule hits, so rule-hit-dependent heads look worse there than in serving (m05
  test_tamper recall 0.47 with tt-mbert-0.5). The "realistic" rows are the items the sensors
  actually send (with rule hits) and are correct; adding rule hits to the m05 rows is an M14
  follow-up.
- **The trained model does not clearly beat the baselines on realistic items.** On the items the
  sensors send, model precision is at or just below the best of rules and the cached LLM judge
  for all three questions (`decision.precision_margin` ≤ 0); in serving the model confirms rule
  hits, so the sensor-level numbers above are what users see. Judge answers are cached and only
  cover items seen before (`--live` re-records, budget-capped).
- **Scanner discovery recall** is below 0.95 offline (missed endpoints are listed per repo in
  the scorecard notes); react-agent has 0 endpoints offline (runtime model selection through
  LangChain helpers), so its instrumentation uses the scenario's reviewed manifest (M13-D1).
- **Golden repos and many sensor cases are ours.** Recall on repos and sets we wrote is
  optimistic; the 15 extended repos (labelled without running the scanner) and the held-out
  sets are the more honest numbers.
- **Python demo targets replay scripted model responses** (D-08); capture, sensors and findings
  on them are real. Live end-to-end variance runs are not part of this build (no provider API
  keys; D-07/D-08). The E2E replay covers both decision modes (trained model and rule
  fallback) but only the four scripted scenarios.
- **Benchmarks ran on a shared developer machine**; each run records the load average.
