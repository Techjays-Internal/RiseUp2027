"""Meeting title rules: slug derivation and alias resolution."""
import re


def meeting_slug(title: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")


def resolve_meeting(title: str, aliases: dict[str, str]) -> str:
    folded = title.casefold()
    for key, slug in aliases.items():
        if key.casefold() == folded:
            return slug
    return meeting_slug(title)


_SLUG = re.compile(r"[a-z0-9-]+")


def is_valid_slug(slug: str) -> bool:
    """Safe as a file-name stem: non-empty lowercase letters, digits and '-' only."""
    return _SLUG.fullmatch(slug) is not None
