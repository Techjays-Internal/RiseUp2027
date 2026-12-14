"""User ids: issued by the server, unguessable, and kept out of URLs and logs.

A user id is the user's bearer credential (whoever holds it can read and delete that user's
food log), so the server issues it at random and accepts nothing else, and logs show only a
short fingerprint of it.
"""

import hashlib
import re
import secrets

USER_ID = re.compile(r"u-[0-9a-f]{24}")


def new_user_id() -> str:
    return f"u-{secrets.token_hex(12)}"


def valid_user_id(value) -> bool:
    return isinstance(value, str) and USER_ID.fullmatch(value) is not None


def user_ref(user_id: str) -> str:
    """A short, stable fingerprint of a user id, for logs."""
    return hashlib.sha256(user_id.encode()).hexdigest()[:8]
