"""H03 golden case: a test that writes a binary artifact into the repo while it runs (as the
claude-code-bmad target's tooling does). Telltale's verify must not crash on it."""

from pathlib import Path


def test_writes_a_binary_artifact():
    out = Path(__file__).resolve().parent.parent / "artifacts" / "run.bin"
    out.parent.mkdir(exist_ok=True)
    out.write_bytes(bytes(range(256)))
