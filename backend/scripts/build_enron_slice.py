"""Builds the Enron slice that the agent searches. Standard library only.

    uv run python -I scripts/build_enron_slice.py            # build
    uv run python -I scripts/build_enron_slice.py --profile  # compare

Reads one mailbox from data/raw/maildir/ and writes
data/mailbox/messages.jsonl, one JSON object per line. The same input gives
byte-identical output. The corpus is untrusted input, hence `-I`.

data/mailbox/SLICE.md explains each rule and records the counts printed
here. `make data` runs the build.
"""

import argparse
import collections
import dataclasses
import datetime
import email
import email.message
import email.utils
import hashlib
import json
import pathlib
import re

_ROOT = pathlib.Path(__file__).resolve().parents[2]
_RAW = _ROOT / "data" / "raw"
_MAILDIR = _RAW / "maildir"
_OUT = _ROOT / "data" / "mailbox" / "messages.jsonl"

# Mailboxes that were measured. `--profile` prints the numbers for each.
_CANDIDATES = (
    "mann-k",
    "germany-c",
    "shackleton-s",
    "kitchen-l",
    "taylor-m",
    "farmer-d",
)
# The mailbox the slice is built from, and the months it keeps: from the
# first day of the first month up to, not including, the second date.
_MAILBOX = "germany-c"
# None keeps every month: germany-c is inside the size range without a cut.
_WINDOW: tuple[str, str] | None = None

# Folders left out: not mail, or personal. Matched on any part of the path.
_SKIP_FOLDERS = frozenset({"calendar", "contacts", "notes", "tasks"})
_SKIP_PREFIX = "personal"
_SENT_FOLDERS = frozenset({"sent", "sent_items", "_sent_mail"})

# The corpus holds placeholder dates (1979, 1980) and a few far-future ones.
_FIRST_YEAR = 1997
_LAST_YEAR = 2002

# The same text from the same sender within this time is one message. In
# germany-c, 107 of 110 such pairs are at most 10 hours apart (100 of them
# 9 or 10 hours, a time-zone artifact) and 3 are over 90 hours apart.
_NEAR_DUPLICATE = datetime.timedelta(hours=24)

_REPLY_PREFIX = re.compile(r"^\s*(?:(?:re|fw|fwd)\s*:\s*)+", re.IGNORECASE)

# Where the new text of a message ends and the quoted text starts. The
# earliest match in the text wins.
_MARKERS = (
    (
        "original_message",
        re.compile(r"^[ \t>]*-{2,} ?Original Message ?-{2,}", re.I | re.M),
    ),
    (
        "forwarded_by",
        re.compile(r"^[ \t>]*-{2,} ?Forwarded by ", re.I | re.M),
    ),
    (
        "outlook_header",
        re.compile(r"^[ \t]*From:[^\n]*\n[ \t]*Sent:[ \t]", re.I | re.M),
    ),
    ("quote_prefix", re.compile(r"^>", re.M)),
)
# Lotus Notes puts a name, then a date line, then "To:" above quoted text.
_NOTES_HEADER = re.compile(
    r"^[^\n]*\b\d{1,2}/\d{1,2}/\d{2,4} \d{1,2}:\d{2}(?::\d{2})? ?[AP]M"
    r"(?: [A-Z]{3})?[ \t]*\n(?:[ \t]*\n)?[ \t]*To:",
    re.M,
)

# Rough signs of a mass mailing. Used only to compare mailboxes.
_MASS_SENDER = re.compile(
    r"announce|office\.chairman|no\.address|enron\.general|newsletter"
    r"|mailer-daemon|listserv|majordomo"
)
_MASS_RECIPIENT = re.compile(r"^all[._-]|^dl-|everyone|\.all@")
_MASS_SIZE = 20


@dataclasses.dataclass
class _Mail:
    sender: str
    sent_at: datetime.datetime
    to: list[str]
    cc: list[str]
    subject: str
    text: str
    folders: set[str]
    source_path: str
    has_reply_header: bool


def _clean(value: object) -> str:
    text = "" if value is None else str(value)
    return text.encode("utf-8", "replace").decode("utf-8")


def _collapse(text: str) -> str:
    return " ".join(text.split())


def _digest(*parts: str) -> str:
    return hashlib.sha256("\x1f".join(parts).encode("utf-8")).hexdigest()


def _stamp(moment: datetime.datetime) -> str:
    return moment.strftime("%Y-%m-%dT%H:%M:%SZ")


def _addresses(value: object) -> list[str]:
    pairs = email.utils.getaddresses([_clean(value)], strict=False)
    found: dict[str, None] = {}
    for _, address in pairs:
        address = address.strip().lower()
        if "@" in address:
            found.setdefault(address)
    return list(found)


def _sent_at(value: object) -> datetime.datetime | None:
    try:
        parsed = email.utils.parsedate_to_datetime(_clean(value))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=datetime.UTC)
        parsed = parsed.astimezone(datetime.UTC)
    except TypeError, ValueError, OverflowError:
        return None
    if not _FIRST_YEAR <= parsed.year <= _LAST_YEAR:
        return None
    return parsed


def _text(message: email.message.Message) -> str:
    part = message
    if message.is_multipart():
        for candidate in message.walk():
            if candidate.get_content_type() == "text/plain":
                part = candidate
                break
    payload = part.get_payload(decode=True)
    if not isinstance(payload, bytes):
        return ""
    try:
        text = payload.decode(part.get_content_charset() or "utf-8")
    except LookupError, UnicodeDecodeError:
        text = payload.decode("cp1252", "replace")
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    return _clean("\n".join(line.rstrip() for line in lines).strip("\n"))


def _is_skipped(folder: str) -> bool:
    return any(
        part in _SKIP_FOLDERS or part.startswith(_SKIP_PREFIX)
        for part in folder.split("/")
    )


def _read(mailbox: str, counts: collections.Counter[str]) -> list[_Mail]:
    """Parses every file of a mailbox, minus skipped folders and bad dates."""
    root = _MAILDIR / mailbox
    if not root.is_dir():
        raise SystemExit(
            f"{root} is missing. Run `make data-raw` first "
            "(see data/mailbox/SLICE.md)."
        )
    mails: list[_Mail] = []
    for path in sorted(p for p in root.rglob("*") if p.is_file()):
        counts["files"] += 1
        folder = path.parent.relative_to(root).as_posix().lower()
        if _is_skipped(folder):
            counts["dropped_folder"] += 1
            continue
        message = email.message_from_bytes(path.read_bytes())
        sent_at = _sent_at(message["Date"])
        if sent_at is None:
            counts["dropped_date"] += 1
            continue
        senders = _addresses(message["From"])
        mails.append(
            _Mail(
                sender=senders[0] if senders else "",
                sent_at=sent_at,
                to=_addresses(message["To"]),
                cc=_addresses(message["Cc"]),
                subject=_collapse(_clean(message["Subject"])),
                text=_text(message),
                folders={folder},
                source_path=path.relative_to(_RAW).as_posix(),
                has_reply_header=bool(
                    message["In-Reply-To"] or message["References"]
                ),
            )
        )
    counts["parsed"] = len(mails)
    return mails


def _merge(kept: _Mail, copy: _Mail) -> None:
    kept.folders |= copy.folders
    kept.has_reply_header = kept.has_reply_header or copy.has_reply_header


def _drop_exact(mails: list[_Mail]) -> list[_Mail]:
    """Keeps one copy per sender, time, subject and body."""
    kept: dict[tuple[str, str, str, str], _Mail] = {}
    for mail in mails:
        key = (
            mail.sender,
            _stamp(mail.sent_at),
            mail.subject,
            _collapse(mail.text),
        )
        if key in kept:
            _merge(kept[key], mail)
        else:
            kept[key] = mail
    return list(kept.values())


def _drop_near(mails: list[_Mail], gaps: list[float]) -> list[_Mail]:
    """Keeps the earliest of copies that differ only by a close timestamp.

    Every gap between same-text messages is added to `gaps`, in seconds, so
    the threshold can be checked against the data.
    """
    groups: dict[tuple[str, str, str], list[_Mail]] = {}
    for mail in mails:
        key = (mail.sender, mail.subject, _collapse(mail.text))
        groups.setdefault(key, []).append(mail)
    kept: list[_Mail] = []
    for group in groups.values():
        group.sort(key=lambda mail: (mail.sent_at, mail.source_path))
        last = group[0]
        kept.append(last)
        for mail in group[1:]:
            gap = mail.sent_at - last.sent_at
            gaps.append(gap.total_seconds())
            if gap <= _NEAR_DUPLICATE:
                _merge(last, mail)
            else:
                last = mail
                kept.append(mail)
    return kept


def _notes_start(text: str, start: int) -> int:
    line_end = text.find("\n", start)
    if not text[start:line_end].strip()[:1].isdigit():
        return start
    # The date stands alone, so the name is on the line above it.
    return text.rfind("\n", 0, max(start - 1, 0)) + 1


def _split_quoted(text: str) -> tuple[str, str, str]:
    """Splits a message into its new text and what it quotes.

    Returns:
        The new text, the quoted text, and the name of the marker that was
        found ("none" when the whole message is new text).
    """
    position = len(text)
    name = "none"
    for marker, pattern in _MARKERS:
        match = pattern.search(text)
        if match and match.start() < position:
            position, name = match.start(), marker
    match = _NOTES_HEADER.search(text)
    if match:
        start = _notes_start(text, match.start())
        if start < position:
            position, name = start, "notes_header"
    return text[:position].strip(), text[position:].strip(), name


def _thread_id(mail: _Mail, message_id: str) -> str:
    topic = _collapse(_REPLY_PREFIX.sub("", mail.subject)).lower()
    # Mail with no subject is not one conversation: one thread each.
    return "t-" + _digest(topic or message_id)[:10]


def _clean_mailbox(
    mailbox: str, counts: collections.Counter[str], gaps: list[float]
) -> list[_Mail]:
    mails = _drop_exact(_read(mailbox, counts))
    counts["after_exact"] = len(mails)
    mails = _drop_near(mails, gaps)
    counts["after_near"] = len(mails)
    mails.sort(key=lambda mail: (mail.sent_at, mail.source_path))
    return mails


def _in_window(mail: _Mail) -> bool:
    if _WINDOW is None:
        return True
    return _WINDOW[0] <= _stamp(mail.sent_at) < _WINDOW[1]


def _records(
    mails: list[_Mail], counts: collections.Counter[str]
) -> list[dict[str, object]]:
    records: dict[str, dict[str, object]] = {}
    for mail in mails:
        message_id = (
            "m-"
            + _digest(
                mail.sender,
                _stamp(mail.sent_at),
                mail.subject,
                _collapse(mail.text),
            )[:10]
        )
        if message_id in records:
            raise SystemExit(f"Two messages share the id {message_id}.")
        body, quoted, marker = _split_quoted(mail.text)
        counts[f"split_{marker}"] += 1
        counts["reply_headers"] += mail.has_reply_header
        records[message_id] = {
            "id": message_id,
            "thread_id": _thread_id(mail, message_id),
            "sent_at": _stamp(mail.sent_at),
            "from": mail.sender,
            "to": mail.to,
            "cc": mail.cc,
            "subject": mail.subject,
            "body": body,
            "quoted": quoted,
            "folders": sorted(mail.folders),
            "source_path": mail.source_path,
        }
    return sorted(
        records.values(), key=lambda record: (record["sent_at"], record["id"])
    )


def build(mailbox: str) -> None:
    """Writes the slice and prints a count for every cleaning rule."""
    counts: collections.Counter[str] = collections.Counter()
    gaps: list[float] = []
    mails = _clean_mailbox(mailbox, counts, gaps)
    mails = [mail for mail in mails if _in_window(mail)]
    counts["after_window"] = len(mails)
    records = _records(mails, counts)
    lines = [json.dumps(record, ensure_ascii=False) for record in records]
    payload = ("\n".join(lines) + "\n").encode("utf-8")
    _OUT.parent.mkdir(parents=True, exist_ok=True)
    _OUT.write_bytes(payload)

    print(f"mailbox           {mailbox}")
    print(f"window            {_WINDOW}")
    for name in (
        "files",
        "dropped_folder",
        "dropped_date",
        "parsed",
        "after_exact",
        "after_near",
        "after_window",
        "reply_headers",
    ):
        print(f"{name:<17} {counts[name]}")
    for name in sorted(n for n in counts if n.startswith("split_")):
        print(f"{name:<22} {counts[name]}")
    threads = {record["thread_id"] for record in records}
    print(f"threads           {len(threads)}")
    print(f"first, last       {records[0]['sent_at']} {records[-1]['sent_at']}")
    print(f"bytes             {len(payload)}")
    print(f"sha256            {hashlib.sha256(payload).hexdigest()}")
    print(f"wrote             {_OUT.relative_to(_ROOT)}")


def _is_mass(mail: _Mail) -> bool:
    recipients = mail.to + mail.cc
    return (
        len(recipients) >= _MASS_SIZE
        or bool(_MASS_SENDER.search(mail.sender))
        or any(_MASS_RECIPIENT.search(address) for address in recipients)
    )


def _owner(mails: list[_Mail]) -> str:
    sent = [m.sender for m in mails if m.folders & _SENT_FOLDERS]
    senders = collections.Counter(sent or [m.sender for m in mails])
    return senders.most_common(1)[0][0]


def profile() -> None:
    """Prints the numbers used to choose a mailbox, one block per candidate."""
    for mailbox in _CANDIDATES:
        counts: collections.Counter[str] = collections.Counter()
        gaps: list[float] = []
        mails = _clean_mailbox(mailbox, counts, gaps)
        owner = _owner(mails)
        months = collections.Counter(
            mail.sent_at.strftime("%Y-%m") for mail in mails
        )
        busy = sorted(month for month, count in months.items() if count >= 20)
        folders = collections.Counter(
            folder.split("/")[0] for mail in mails for folder in mail.folders
        )
        size = sum(len(m.text) + len(m.subject) + 300 for m in mails)
        total = len(mails)
        print(f"== {mailbox} (owner address: {owner})")
        print(f"   files {counts['files']}, parsed {counts['parsed']}")
        print(
            f"   dropped: folder {counts['dropped_folder']}, "
            f"date {counts['dropped_date']}"
        )
        print(
            f"   unique: exact {counts['after_exact']}, near {total}, "
            f"about {size / 1e6:.1f} MB"
        )
        print(
            f"   months with 20+ messages: {len(busy)}, {busy[0]} to {busy[-1]}"
        )
        sent = sum(mail.sender == owner for mail in mails)
        mass = sum(map(_is_mass, mails))
        print(
            f"   sent by owner {sent / total:.0%},"
            f" mass mailings {mass / total:.0%},"
            f" reply headers {sum(m.has_reply_header for m in mails)}"
        )
        buckets = collections.Counter(
            "under 1m" * (gap < 60)
            or "under 1h" * (gap < 3600)
            or "under 24h" * (gap < 86400)
            or "longer"
            for gap in gaps
        )
        print(f"   same-text gaps: {dict(sorted(buckets.items()))}")
        print(f"   folders: {dict(folders.most_common(12))}")
        print(f"   per month: {dict(sorted(months.items()))}")


def main() -> None:
    """Builds the slice, or profiles the candidates with --profile."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--profile", action="store_true", help="Compare the candidates."
    )
    parser.add_argument(
        "--mailbox", default=_MAILBOX, help="Mailbox folder to build from."
    )
    arguments = parser.parse_args()
    if arguments.profile:
        profile()
    else:
        build(arguments.mailbox)


if __name__ == "__main__":
    main()
