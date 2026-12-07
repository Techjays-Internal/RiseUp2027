"""The labelled demo dataset tags every record and agrees with the deterministic matcher (no LLM)."""

from gst_recon.data.labelled import STATUS_MEANING, labelled_rows, write
from gst_recon.data.models import Status


def test_every_record_labelled_and_matcher_agrees(data_dir, tmp_path):
    rows = labelled_rows(data_dir)
    assert {r["status"] for r in rows} == set(Status) == set(STATUS_MEANING)
    assert all(r["matcher_agrees"] and r["what_it_means"] and r["what_to_do"] for r in rows)
    write(rows, tmp_path)
    text = (tmp_path / "labelled_dataset.md").read_text()
    assert text.index("## PROBABLE_MATCH") < text.index("## MATCHED")
