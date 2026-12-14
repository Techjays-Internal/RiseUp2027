from csvreport.cli import main


def test_cli(tmp_path, capsys):
    src = tmp_path / "sales.csv"
    src.write_text("region,amount\nnorth,10\nsouth,5\nnorth,2.5\n")
    assert main([str(src)]) == 0
    assert "north: 12.50 EUR" in capsys.readouterr().out
    assert (tmp_path / "sales.csv.report.txt").exists()
