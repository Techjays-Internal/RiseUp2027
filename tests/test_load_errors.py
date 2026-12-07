"""Broken input files stop the run with the file, line and field named (no LLM)."""

import pytest

from evals.faults import _data_variant
from gst_recon.agent.graph import run
from gst_recon.agent.toolkit import Toolkit
from gst_recon.tools.load import DataError, load_gstr2b


def test_malformed_amount_names_line_and_field(data_dir):
    with pytest.raises(DataError, match=r"purchase_register.csv line 6: taxable_value is not a number: '12,34O.00'"):
        Toolkit(_data_variant(data_dir, "malformed"))


def test_not_a_gstr2b_document(tmp_path):
    (tmp_path / "gstr2b.json").write_text('{"data": {}}')
    with pytest.raises(DataError, match="not a GSTR-2B document"):
        load_gstr2b(tmp_path / "gstr2b.json")


def test_run_stops_before_any_model_call(data_dir, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    result = run("anything", _data_variant(data_dir, "malformed"), verbose=False, model=object())
    assert result.answer.startswith("Stopped: could not load the data.") and result.stats["model_calls"] == 0


def test_empty_data_says_so(data_dir):
    summary = Toolkit(_data_variant(data_dir, "empty")).reconciliation_summary()
    assert summary["total_results"] == 0 and "empty" in summary["note"]
