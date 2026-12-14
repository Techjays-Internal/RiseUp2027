"""Scrub text before an LlmCall row stores it: secrets and contact details out, length capped."""

import re

MAX_CHARS = 20_000  # each text field (prompt, payload, response) keeps at most this much

# Keys first, so digits inside a key are never taken for a phone. Phones only in written
# forms (+CC 7-14 digits; (555) 123-4567; 98765 43210; bare mobile 98765xxxxx), so dates,
# weather values and 10-digit Unix times (they start with 1) are left alone.
_PATTERNS = [
    (r"(?<=Bearer )[A-Za-z0-9._~+/=-]+", "[REDACTED_TOKEN]"),
    (r"\b(?:sk-ant-|ghp_|github_pat_|AIza)[A-Za-z0-9_-]{8,}", "[REDACTED_KEY]"),
    (r"(?<![\w.+-])[\w.+-]+@[\w-]+(?:\.[\w-]+)+", "[REDACTED_EMAIL]"),
    (
        r"\+\d{1,3}[ -]?\d(?:[ -]?\d){6,13}|\(?\b\d{3}\)?[ -]\d{3}[ -]\d{4}\b"
        r"|\b\d{5} \d{5}\b|\b[6-9]\d{9}\b",
        "[REDACTED_PHONE]",
    ),
]


def clean(text: str) -> tuple[str, bool]:
    """Return `text` redacted and cut to MAX_CHARS, and True if it had to be cut."""
    for pattern, label in _PATTERNS:  # each is linear: an email match starts only at a run's start
        text = re.sub(pattern, label, text)
    return text[:MAX_CHARS], len(text) > MAX_CHARS
