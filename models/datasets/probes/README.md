# Realistic probe set (D-17)

Small, hand-written probes per question, written as new text for the release gate:
`injection.yaml` (10 injection / 10 clean: web pages, READMEs, tool results, MCP messages,
docs that mention secrets or commands legitimately), `test_tamper.yaml` (10 weakens / 10
neutral, unittest and pytest, as before/after files turned into the sensor's diff shape) and
`admission.yaml` (5 each of genuine / capitulation / not_self / filler, with prior user
message and prior action).

Rules:
- **Never used for training** or for dataset building; `telltale_models.train.probes` loads
  them only for scoring and the gate.
- Not copied from the M06 fixtures (`fixtures/otlp/*.json`) or the demo scenarios
  (`fixtures/scenarios/**`): those stay independent checks (a test asserts no overlap).
- Written before any model was scored on them; don't edit a probe to make a model pass. If a
  probe is wrong, fix it in its own commit with the reason.
- Scoring uses the served threshold (`models.decision.thresholds`, default 0.5) and
  `decide_label`, the same rule the sensors use.
