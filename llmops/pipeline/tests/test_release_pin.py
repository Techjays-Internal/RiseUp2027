import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from publish_model import pin_dockerfile_sha  # noqa: E402

OLD = "a" * 64
NEW = "b" * 64


def test_pin_replaces_the_single_arg(tmp_path):
    d = tmp_path / "Dockerfile"
    d.write_text(f"FROM x\nARG MODEL_SHA256={OLD}\nRUN echo\n")
    pin_dockerfile_sha(d, NEW)
    assert f"ARG MODEL_SHA256={NEW}" in d.read_text()
    assert OLD not in d.read_text()


def test_pin_ignores_missing_or_unpinned_dockerfile(tmp_path):
    pin_dockerfile_sha(tmp_path / "missing", NEW)          # no error
    d = tmp_path / "Dockerfile"
    d.write_text("FROM x\n")
    pin_dockerfile_sha(d, NEW)
    assert d.read_text() == "FROM x\n"
