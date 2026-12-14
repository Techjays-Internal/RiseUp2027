import types

from dice_game import agent as game


def test_tools(monkeypatch):
    monkeypatch.setattr(game.random, "randint", lambda a, b: 4)
    monkeypatch.setenv("PLAYER_NAME", "Ada")
    assert game.roll_dice() == "4"
    assert game.get_player_name() == "Ada"


def test_play_uses_agent(monkeypatch):
    seen = []

    def fake_run_sync(prompt, **kw):
        seen.append(prompt)
        return types.SimpleNamespace(output="Ada, you win!")

    monkeypatch.setattr(game.agent, "run_sync", fake_run_sync)
    assert game.play(4) == "Ada, you win!"
    assert seen == ["My guess is 4"]
