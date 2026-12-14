"""Check that the local subAPI gateway is up, without making a model call.

python manage.py check_subapi
"""

from typing import Any

import httpx
from django.core.management.base import BaseCommand, CommandError

from agent.llm import SUBAPI_BASE_URL, SUBAPI_MODEL


class Command(BaseCommand):
    """Ask the gateway for its model list; this costs nothing and runs no model."""

    help = "Check that the subAPI gateway answers (no model call)"

    def handle(self, *args: Any, **opts: Any) -> None:
        """Print the gateway address, whether it answers and whether it offers SUBAPI_MODEL.

        Args:
            *args: Unused positional arguments from Django.
            **opts: Django's options, unused.

        Raises:
            CommandError: The gateway did not answer.
        """
        url = SUBAPI_BASE_URL.rstrip("/") + "/models"
        self.stdout.write(f"subAPI gateway: {SUBAPI_BASE_URL}")
        try:
            resp = httpx.get(url, timeout=5)
            resp.raise_for_status()
        except httpx.HTTPError as exc:
            raise CommandError(
                f"the gateway did not answer ({type(exc).__name__}): start subAPI with npm start"
            ) from exc
        ids = [m.get("id") for m in resp.json().get("data", [])]
        self.stdout.write(f"gateway answers: {len(ids)} models")
        found = "yes" if SUBAPI_MODEL in ids else "no"
        self.stdout.write(f"{SUBAPI_MODEL} offered: {found}")
