"""Which model to use for which kind of task, overridable from the environment."""

import os

DEFAULTS = {"fast": "gpt-4o-mini", "smart": "gpt-4o"}


def pick_model(tier: str) -> str:
    """Model name for a tier; env var PICKER_MODEL_<TIER> wins over the default."""
    tier = tier if tier in DEFAULTS else "fast"
    return os.environ.get(f"PICKER_MODEL_{tier.upper()}", DEFAULTS[tier])


def tier_for(question: str) -> str:
    return "smart" if len(question.split()) > 20 or "compare" in question.lower() else "fast"
