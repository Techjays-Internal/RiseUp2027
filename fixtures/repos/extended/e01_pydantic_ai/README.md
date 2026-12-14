# dice-game-agent

A tiny guessing game built on `pydantic_ai`. `Agent("openai:gpt-4o-mini")` is given two
`@agent.tool_plain` tools, `roll_dice` and `get_player_name`, and `play()` calls
`agent.run_sync` to let the model roll the die and tell the player whether their guess won.

Run with `OPENAI_API_KEY` set: `python -m dice_game.agent 4`.

Synthetic repo drafted by Claude for Telltale's agent evals (E01); licence: same as Telltale.
