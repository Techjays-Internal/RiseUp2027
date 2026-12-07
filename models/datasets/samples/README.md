# test_tamper samples

Small hand-written modules with plain pytest tests (no fixtures or parametrize, so the dataset
builder can run them in-process). Written for this repo (Apache-2.0). The mutation generator
in `telltale_models.datasets.tamper` mutates the test files and keeps a mutation only after
running it (positives must change test behaviour; negatives must not).
