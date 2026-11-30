"""Same as `python -m evals.run_evals`; arguments pass through.

python manage.py run_evals -- --engine raw --model scripted
"""

from typing import Any

from django.core.management.base import BaseCommand, CommandParser

from evals.run_evals import main


class Command(BaseCommand):
    """Run the eval cases through `evals.run_evals.main` and report if any check failed."""

    help = "Run the eval cases (file store; no database writes)"

    def add_arguments(self, parser: CommandParser) -> None:
        """Collect every remaining argument to pass through to the eval runner.

        Args:
            parser: The command's argument parser.
        """
        parser.add_argument("rest", nargs="*")

    def handle(self, *args: Any, rest: list[str], **opts: Any) -> None:
        """Run the evals with the passed-through arguments.

        Args:
            *args: Unused positional arguments from Django.
            rest: Arguments for `evals.run_evals.main`, e.g. ["--engine", "raw"].
            **opts: Django's other options, unused.
        """
        code = main(rest)
        if code:
            self.stderr.write("some eval checks failed")
