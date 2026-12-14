import json
import types

from pipeline import enrich
from pipeline.main import run


def test_run_end_to_end(monkeypatch, tmp_path):
    calls = []

    def fake_get(url, timeout):
        calls.append(url)
        return types.SimpleNamespace(
            raise_for_status=lambda: None, json=lambda: {"region": "Europe"}
        )

    monkeypatch.setattr(enrich.requests, "get", fake_get)
    src = tmp_path / "in.csv"
    src.write_text("name,country\nAda,fr\nBob,fr\n", encoding="utf-8")
    dst = tmp_path / "out.json"
    assert run(str(src), str(dst)) == 2
    data = json.loads(dst.read_text(encoding="utf-8"))
    assert [r["region"] for r in data] == ["Europe", "Europe"]
    assert len(calls) == 1
