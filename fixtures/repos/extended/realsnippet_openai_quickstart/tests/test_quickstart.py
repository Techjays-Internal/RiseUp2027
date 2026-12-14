import types

from quickstart import chat, cli


def test_respond_and_chat(monkeypatch, capsys):
    monkeypatch.setattr(chat.client.responses, "create", lambda **kw: types.SimpleNamespace(output_text="Arr, isinstance!"))
    msg = types.SimpleNamespace(content="Arr, use isinstance(obj, cls)")
    monkeypatch.setattr(chat.client.chat.completions, "create", lambda **kw: types.SimpleNamespace(choices=[types.SimpleNamespace(message=msg)]))
    assert cli.main(["how?"]) == 0
    assert "Arr, isinstance!" in capsys.readouterr().out
    assert chat.pirate_chat("how?").startswith("Arr, use")
