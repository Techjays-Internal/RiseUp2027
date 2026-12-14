import json

from standup_copilot.domain.entities.judge import JudgeItem, JudgeVerdict
from standup_copilot.domain.usecases.build_judge_set import KeyEntry
from standup_copilot.presentation import cli, di
from standup_copilot.presentation import judge_files as jf


def test_sheet_labels_judge_and_agreement_round_trip(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(jf, "JUDGE_DIR", tmp_path)
    items = [JudgeItem(f"j0{n}", "extraction", "ev", f"claim {n}") for n in range(1, 5)]
    key = [KeyEntry("j01", "c1", ""), KeyEntry("j02", "c1", "owner"),
           KeyEntry("j03", "c2", ""), KeyEntry("j04", "c2", "date")]
    monkeypatch.setattr(di, "judge_sources", lambda e, r: ([], []))
    monkeypatch.setattr("standup_copilot.domain.usecases.build_judge_set.build_judge_set",
                        lambda e, r, size, seed: (items, key))
    assert cli.main(["judge-sheet"]) == 0
    sheet = (tmp_path / "sheet.csv").read_text()
    assert "your_label" in sheet and "owner" not in sheet  # the key is not in the sheet

    # the human fills in labels (S/U)
    rows = sheet.splitlines()
    labels = {"j01": "S", "j02": "U", "j03": "S", "j04": "S"}
    out = [rows[0]] + [r.replace(",,", f",{labels[r.split(',')[0]]},", 1) if r.split(',')[0] in labels
                       else r for r in rows[1:]]
    (tmp_path / "sheet.csv").write_text("\n".join(out) + "\n")
    assert cli.main(["judge-sheet"]) == 1  # refuses to overwrite your labels

    verdicts = {"j01": "supported", "j02": "unsupported", "j03": "unsupported", "j04": "unsupported"}
    monkeypatch.setattr(di, "run_judge",
                        lambda its, model=None: [JudgeVerdict(i.id, verdicts[i.id]) for i in its])
    assert cli.main(["judge-run"]) == 0
    capsys.readouterr()
    assert cli.main(["judge-agreement"]) == 0
    out = capsys.readouterr().out
    assert "agreement: 2/4 (50%)" in out
    assert "deliberately corrupted claims caught: you 1/2, judge 2/2" in out
    result = json.loads((tmp_path / "agreement.json").read_text())
    assert result["disagreements"] == ["j03", "j04"] and result["judge_strict"] == 2
