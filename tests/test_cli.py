import json

from support_resolver.cli import load_input, make_approver

TICKET = {"from": "a@example.com", "subject": "s", "body": "b"}


def test_load_bare_ticket(tmp_path):
    p = tmp_path / "t.json"
    p.write_text(json.dumps(TICKET))
    assert load_input(p) == (TICKET, None)


def test_load_case_file(tmp_path):
    p = tmp_path / "c.json"
    overrides = {"orders": []}
    p.write_text(json.dumps({"id": "x", "seed_overrides": overrides, "ticket": TICKET}))
    assert load_input(p) == (TICKET, overrides)


def test_make_approver():
    assert make_approver(None) is None
    assert make_approver("approve")({"amount": 80}) == "approve"
    assert make_approver("deny")({"amount": 80}) == "deny"


def test_cli_loop_flag_parses(monkeypatch):
    import pytest

    from support_resolver import cli

    with pytest.raises(SystemExit) as e:
        cli.main(["x.json", "--loop", "bogus"])
    assert e.value.code == 2

    seen = {}

    def fake_load():
        seen["loaded"] = True
        raise SystemExit(0)

    monkeypatch.setattr(cli, "load_settings", fake_load)
    with pytest.raises(SystemExit) as e:
        cli.main(["x.json", "--loop", "raw"])
    assert e.value.code == 0 and seen["loaded"]
