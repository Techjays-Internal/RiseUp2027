"""Build release notes from commit subjects and publish them."""

import sys

from relnotes.gateway import GatewayClient
from relnotes.webhook import post_to_chat

PROMPT = """Write user-facing release notes (Added / Fixed / Changed) for these commits:
{commits}"""


def build_notes(commits: list[str], gateway: GatewayClient | None = None, publish: bool = True) -> str:
    gateway = gateway or GatewayClient()
    notes = gateway.generate(PROMPT.format(commits="\n".join(f"- {c}" for c in commits)))
    if publish:
        post_to_chat(notes)
    return notes


if __name__ == "__main__":
    print(build_notes([line.strip() for line in sys.stdin if line.strip()]))
