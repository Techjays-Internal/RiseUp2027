"""Dice game: a pydantic_ai agent that rolls a die and greets the player by name."""

import os
import random
import sys

from pydantic_ai import Agent

agent = Agent(
    "openai:gpt-4o-mini",
    system_prompt=(
        "You're a dice game. Roll the die and see if the number matches the user's guess. "
        "If so, tell them they're a winner. Use the player's name in the response."
    ),
)


@agent.tool_plain
def roll_dice() -> str:
    """Roll a six-sided die and return the result."""
    return str(random.randint(1, 6))


@agent.tool_plain
def get_player_name() -> str:
    """Get the player's name."""
    return os.environ.get("PLAYER_NAME", "Anonymous")


def play(guess: int) -> str:
    result = agent.run_sync(f"My guess is {guess}")
    return result.output


if __name__ == "__main__":
    print(play(int(sys.argv[1]) if len(sys.argv) > 1 else 4))
