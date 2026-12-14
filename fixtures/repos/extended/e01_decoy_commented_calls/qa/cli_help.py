"""Help text for the command line entry point."""

SDK_HINT = "client.chat.completions.create(model=...)"


def help_text() -> str:
    return (
        "usage: python -m qa.agent QUESTION\n"
        "Set OPENAI_API_KEY first. Under the hood this runs " + SDK_HINT + "."
    )
