"""Check that the Claude credentials are present, without printing them.

python manage.py check_keys            # free: looks for the key or an `ant` sign-in
python manage.py check_keys --ping     # one tiny billed call to prove the key works
"""

import os
import shutil
import subprocess
from typing import Any

from django.core.management.base import BaseCommand, CommandParser

from agent.llm import DEFAULT_MODEL


class Command(BaseCommand):
    """Report whether an API key or `ant` sign-in is present; optionally make one test call."""

    help = "Check Claude API credentials (never prints a key)"

    def add_arguments(self, parser: CommandParser) -> None:
        """Add the --ping flag.

        Args:
            parser: The command's argument parser.
        """
        parser.add_argument("--ping", action="store_true")

    def handle(self, *args: Any, ping: bool, **opts: Any) -> None:
        """Print which credentials are present and, with --ping, the result of one call.

        Args:
            *args: Unused positional arguments from Django.
            ping: Make one small billed call to the default model.
            **opts: Django's other options, unused.
        """
        has_key = bool(os.environ.get("ANTHROPIC_API_KEY"))
        self.stdout.write(f"ANTHROPIC_API_KEY set: {'yes' if has_key else 'no'}")
        if shutil.which("ant"):
            status = subprocess.run(["ant", "auth", "status"], capture_output=True, text=True)
            self.stdout.write(
                "ant auth status: " + ("signed in" if status.returncode == 0 else "not signed in")
            )
        else:
            self.stdout.write("ant CLI: not installed")
        if ping:
            import anthropic

            client = anthropic.Anthropic()
            resp = client.messages.create(
                model=DEFAULT_MODEL,
                max_tokens=16,
                messages=[{"role": "user", "content": "Reply with OK."}],
            )
            self.stdout.write(
                f"ping ok: model={resp.model} in={resp.usage.input_tokens} "
                f"out={resp.usage.output_tokens}"
            )
