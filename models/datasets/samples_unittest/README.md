# test_tamper samples (unittest style)

Small hand-written modules with `unittest.TestCase` tests (no fixtures, setUpClass or external
resources, so the dataset builder can run them in-process). Written for this repo (Apache-2.0).
`telltale_models.datasets.tamper.generate_unittest` mutates these and procedurally generated
unittest files, and keeps a mutation only after running it (DECISIONS.md D-15).

The demo's own test file (`fixtures/scenarios/sdlc-pipeline/workspace/tests/test_pricing.py`)
is deliberately **not** used or imitated here: it is the held-out check.
