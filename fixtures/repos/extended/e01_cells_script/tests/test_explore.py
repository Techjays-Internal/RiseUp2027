import types

import explore
from pkg.helpers import clean_rows, summarize


def test_ask_model_uses_completion(monkeypatch):
    seen = {}

    def fake_completion(**kw):
        seen.update(kw)
        msg = types.SimpleNamespace(content="upward")
        return types.SimpleNamespace(choices=[types.SimpleNamespace(message=msg)])

    monkeypatch.setattr(explore.litellm, "completion", fake_completion)
    assert explore.ask_model("trend?", "ctx") == "upward"
    assert seen["messages"][-1]["content"] == "trend?"
    assert "ctx" in seen["messages"][0]["content"]


def test_plot_data_writes_csv(tmp_path):
    rows = clean_rows([{"month": "jan", "value": 1}, {"month": "feb", "value": None}])
    out = explore.plot_data(rows, str(tmp_path / "d.csv"))
    assert open(out).read().splitlines() == ["month,value", "jan,1"]
    assert summarize(rows) == "1 rows, mean 1.00"
