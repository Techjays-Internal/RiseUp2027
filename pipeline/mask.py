"""Mask personal and company details in email text before a model sees it.

Masked: email addresses, web links, phone numbers, street addresses, people's names after a
greeting or sign-off, the sender's company name (from its domain), and the sender domain itself
(replaced by a stable keyed code, so "same sender" survives without saying who).
Kept: BuySell / PO / trailer / pickup numbers, dates, quantities, material words: the model
needs those to decide. Rules only, no model, no I/O.
"""

from __future__ import annotations

import hashlib
import hmac
import os
import secrets
import re

# header lines inside forwarded / quoted mail: the whole value goes (names, addresses, recipients)
HEADER = re.compile(r"(?im)\b(From|To|Cc|Bcc|Reply-To|Sent by|On behalf of)\s*:\s*[^\n|]*?(?=\s+(?:Sent|Date|Subject|To|Cc)\s*:|\n|\||$)")
# any word character glued to "@" (an address, even one split by a space), an @-mention of a person, a link, a phone
LEAK = re.compile(r"[\w.+'\]-]@\s?[A-Za-z\[]|(?<![\w])@[A-Z][a-z]|https?://|\(?\b\d{3}\)?[\s.-]\d{3}[\s.-]\d{4}\b")
EMAIL = re.compile(r"[\w.+'\[\]-]+@\s?[A-Za-z][\w-]*(?:\s?\.[A-Za-z][\w-]*)*")   # also "name@company .com"
MENTION = re.compile(r"(?<![\w])@([A-Z][a-z'-]+)(?:\s+[A-Z][a-z'-]+)?")             # Teams / Outlook @-mentions
URL = re.compile(r"(?:https?://|\bwww\.)\S*", re.I)    # no \b before http: "Linkhttps://..." happens
# phone shapes only (separators or +country), so 7-digit BuySell and PO numbers stay
PHONE = re.compile(r"(?:\+\d{1,3}[\s.-]?)?\(?\b\d{3}\)?[\s.-]\d{3}[\s.-]\d{4}\b(?:\s*(?:x|ext\.?)\s*\d{1,5})?", re.I)
STREET = re.compile(
    r"\b\d{1,6}\s+(?:[NSEW]\.?\s+)?(?:[A-Z][\w'-]*\s+){1,3}"
    r"(?:St|Street|Ave|Avenue|Rd|Road|Blvd|Boulevard|Dr|Drive|Ln|Lane|Way|Hwy|Highway|Pkwy|Parkway|Ct|Court|Pl|Place|Cir|Circle)\b\.?")
NAME_AFTER = re.compile(
    r"\b(Hi|Hello|Hey|Dear|Good\s+(?:morning|afternoon|evening)|Thanks|Thank\s+you|Regards|Best\s+regards|Best|Cheers|"
    r"Sincerely|Kind\s+regards|Warm\s+regards|Respectfully)(,?\s+)((?:[A-Z][a-z'-]+)(?:\s+[A-Z][a-z'-]+)?)\b")
NOT_NAMES = {"Team", "All", "Everyone", "Sir", "Madam", "There", "Again", "Much", "So", "For", "In", "And", "The", "You"}
GENERIC = {"gmail", "outlook", "yahoo", "hotmail", "icloud", "aol", "live", "msn", "com", "net", "org", "co"}
# a capitalised name right after a role word: "driver Mike", "contact Jo Smith", "attn: Pat", "ask for Lee"
ROLE_NAME = re.compile(
    r"\b((?i:drivers?|contact|attn|attention|dispatcher|operator|rep|representative|ask\s+for|speak\s+(?:to|with)|"
    r"talk\s+to|reach\s+out\s+to|call|text|cc)\s*:?\s+)((?:[A-Z][a-z'-]+)(?:\s+[A-Z][a-z'-]+)?)\b")
NOT_AFTER_ROLE = NOT_NAMES | {
    "Me", "Us", "Them", "Him", "Her", "Our", "Your", "This", "That", "Today", "Tomorrow", "Plant", "Mill", "Dispatch",
    "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday", "January", "February", "March",
    "April", "May", "June", "July", "August", "September", "October", "November", "December"}


def _key() -> bytes:
    """Secret for sender codes. A plain hash of a domain can be reversed by hashing a list of domains,
    so codes are keyed: MASK_KEY env var, else the file named by MASK_KEY_FILE (created with a random
    key if missing), else a random key for this process only. The key is never written into an export."""
    global _KEY
    if _KEY is None:
        if os.environ.get("MASK_KEY"):
            _KEY = os.environ["MASK_KEY"].encode()
        elif os.environ.get("MASK_KEY_FILE"):
            p = os.environ["MASK_KEY_FILE"]
            if not os.path.exists(p):
                with open(p, "w", encoding="utf-8") as f:
                    f.write(secrets.token_hex(32))
            _KEY = open(p, encoding="utf-8").read().strip().encode()
        else:
            _KEY = secrets.token_bytes(32)
    return _KEY


_KEY: bytes | None = None


def org_code(domain: str) -> str:
    d = (domain or "").lower().strip()
    return "org_" + hmac.new(_key(), d.encode(), hashlib.sha256).hexdigest()[:8] if d else "org_none"


def _org_words(domain: str) -> list[str]:
    parts = (domain or "").lower().split(".")
    return [p for p in parts[:-1] if len(p) >= 4 and p not in GENERIC]


def mask_text(text: str, sender_domain: str = "") -> str:
    t = text or ""
    t = HEADER.sub(lambda m: f"{m.group(1)}: [CONTACT]", t)
    t = EMAIL.sub("[EMAIL]", t)
    t = MENTION.sub("@[NAME]", t)
    t = URL.sub("[URL]", t)
    t = PHONE.sub("[PHONE]", t)
    t = STREET.sub("[ADDRESS]", t)
    t = NAME_AFTER.sub(lambda m: m.group(0) if m.group(3).split()[0] in NOT_NAMES
                       else f"{m.group(1)}{m.group(2)}[NAME]", t)
    t = ROLE_NAME.sub(lambda m: m.group(0) if m.group(2).split()[0] in NOT_AFTER_ROLE else f"{m.group(1)}[NAME]", t)
    for w in _org_words(sender_domain):
        t = re.sub(rf"\b{re.escape(w)}\b", "[SENDER_ORG]", t, flags=re.I)
    return t


def mask_features(x: str) -> str:
    """Mask the feature string built for keep/skip ("subject || own text || tags")."""
    subj, own, tags = (x.split(" || ") + ["", "", ""])[:3]
    m = re.search(r"\bdom_(\S+)", tags)
    domain = m.group(1).replace("_", ".") if m else ""
    tags = re.sub(r"\bdom_\S+", "dom_" + org_code(domain), tags)
    return f"{mask_text(subj, domain)} || {mask_text(own, domain)} || {tags}"


def assert_masked(text: str) -> str:
    """Guard before any model call: refuse text that still holds an email address, phone number or link."""
    m = LEAK.search(text or "")
    if m:
        raise ValueError("unmasked contact detail in model input; mask first (pipeline/mask.py)")
    return text


class Masker:
    """Reversible masking for display: numbered placeholders ([NAME_1], [EMAIL_2], ...) and a lookup table
    kept in memory only. The model sees only masked text; `restore` puts the real values back in its answer
    for the screen. The table is never written to disk and never sent to the model."""

    def __init__(self):
        self.table: dict[str, str] = {}
        self._seen: dict[tuple[str, str], str] = {}

    def _ph(self, kind: str, value: str) -> str:
        key = (kind, value.strip().lower())
        if key not in self._seen:
            n = sum(1 for k in self._seen if k[0] == kind) + 1
            self._seen[key] = f"[{kind}_{n}]"
            self.table[self._seen[key]] = value.strip()
        return self._seen[key]

    def mask(self, text: str, sender_domain: str = "") -> str:
        t = text or ""
        t = HEADER.sub(lambda m: f"{m.group(1)}: " + self._ph("CONTACT", m.group(0).split(":", 1)[1]), t)
        t = EMAIL.sub(lambda m: self._ph("EMAIL", m.group(0)), t)
        t = MENTION.sub(lambda m: "@" + self._ph("NAME", m.group(0)[1:]), t)
        t = URL.sub(lambda m: self._ph("URL", m.group(0)), t)
        t = PHONE.sub(lambda m: self._ph("PHONE", m.group(0)), t)
        t = STREET.sub(lambda m: self._ph("ADDRESS", m.group(0)), t)
        t = NAME_AFTER.sub(lambda m: m.group(0) if m.group(3).split()[0] in NOT_NAMES
                           else f"{m.group(1)}{m.group(2)}" + self._ph("NAME", m.group(3)), t)
        t = ROLE_NAME.sub(lambda m: m.group(0) if m.group(2).split()[0] in NOT_AFTER_ROLE
                          else m.group(1) + self._ph("NAME", m.group(2)), t)
        for w in _org_words(sender_domain):
            t = re.sub(rf"\b{re.escape(w)}\b", lambda m: self._ph("SENDER_ORG", m.group(0)), t, flags=re.I)
        return t

    def restore(self, text: str) -> str:
        return re.sub(r"\[[A-Z_]+_\d+\]", lambda m: self.table.get(m.group(0), m.group(0)), text or "")
