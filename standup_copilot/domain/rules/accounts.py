"""Account key and source-id rules."""
import hashlib


def account_key(email: str) -> str:
    """First 12 hex chars of sha256 of the normalised email."""
    return hashlib.sha256(email.strip().lower().encode("utf-8")).hexdigest()[:12]


def split_source_id(source_id: str) -> tuple[str, str]:
    """``"key:msg"`` -> ``("key", "msg")``; ``("", source_id)`` when there is no ``:``."""
    key, sep, message_id = source_id.partition(":")
    return (key, message_id) if sep else ("", source_id)


def join_source_id(key: str, message_id: str) -> str:
    return f"{key}:{message_id}"
