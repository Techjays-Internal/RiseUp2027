"""Email-content graders, behind one switch (`--email-grader` or EMAIL_GRADER in .env).

Each grader takes (case, run) and returns True/False, or None when the case sets no expectation.

  code  (default) cheap and repeatable: every group in expected["email_must_mention"] must have at least one
        of its phrases in the draft, e.g. [["route planning"], ["Falconvale", "logistics firm"]].
  jev   placeholder for the owner's "Jev decision model" (2026-12-03). Not wired yet: its interface is not
        known. Implement `jev_email_grader` with the same signature and select it with --email-grader jev.
"""

from __future__ import annotations

import os
from typing import Callable

Grader = Callable[[dict, dict], "bool | None"]


def code_email_grader(case: dict, run: dict) -> bool | None:
    groups = case["expected"].get("email_must_mention")
    if not groups:
        return None
    draft = ((run.get("result") or {}).get("outreach_draft") or "").lower()
    return all(any(p.lower() in draft for p in group) for group in groups)


def jev_email_grader(case: dict, run: dict) -> bool | None:
    raise NotImplementedError("The Jev decision model grader is not wired yet; use --email-grader code.")


EMAIL_GRADERS: dict[str, Grader] = {"code": code_email_grader, "jev": jev_email_grader}


def get_email_grader(name: str | None = None) -> Grader:
    name = (name or os.getenv("EMAIL_GRADER") or "code").strip().lower()
    if name not in EMAIL_GRADERS:
        raise SystemExit(f"unknown email grader {name!r}; choose from {sorted(EMAIL_GRADERS)}")
    return EMAIL_GRADERS[name]
