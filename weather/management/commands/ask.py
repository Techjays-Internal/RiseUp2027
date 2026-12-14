"""Ask the agent from the command line, reading from the database, and save the run.

python manage.py ask "Will it rain in Chennai tomorrow?"
python manage.py ask "..." --as-of 2026-11-18 --engine raw --model subapi
"""

import datetime as dt
import json
from typing import Any

from django.core.management.base import BaseCommand, CommandParser

from agent import engine_for
from agent.llm import make_model
from weather.persist import save_run
from weather.store import DjangoStore


class Command(BaseCommand):
    """Run the agent on one question against the database, print the answer, save the run."""

    help = "Run the agent against the database and store the run"

    def add_arguments(self, parser: CommandParser) -> None:
        """Add the question and the --engine, --model and --as-of options.

        Args:
            parser: The command's argument parser.
        """
        parser.add_argument("question")
        parser.add_argument("--engine", choices=["raw", "graph"], default="graph")
        parser.add_argument("--model", default="scripted")
        parser.add_argument("--as-of", default=dt.date.today().isoformat())

    def handle(
        self, *args: Any, question: str, engine: str, model: str, as_of: str, **opts: Any
    ) -> None:
        """Run the chosen engine and model, print the answer and the saved run id.

        Args:
            *args: Unused positional arguments from Django.
            question: The question to ask.
            engine: "graph" (LangGraph) or "raw" (hand-written loop).
            model: The model kind passed to `agent.llm.make_model`.
            as_of: The asking day, YYYY-MM-DD.
            **opts: Django's other options (verbosity and the like), unused.
        """
        result = engine_for(engine).run(
            question,
            dt.date.fromisoformat(as_of),
            make_model(model),
            store=DjangoStore(),
            echo=True,
        )
        run = save_run(result)
        self.stdout.write(json.dumps(result.answer, indent=2))
        self.stdout.write(f"saved run {run.id} ({result.trace_path})")
