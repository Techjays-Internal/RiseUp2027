"""A snapshot: one whole compiled memory, named by what is in it.

Compiling mail gives claims and aliases. A snapshot fixes one such
result together with the mail it was compiled from, and gets its id from
a digest of all of it. The same content always gets the same id, so a
run that names its snapshot names exactly the memory it could read.

A snapshot is checked before it is stored: every claim must come from
mail of the snapshot, quote that mail exactly, and link only to earlier
claims of the same snapshot.
"""

from collections.abc import Iterable, Mapping
import hashlib
import json

import pydantic

from utility_driven_rag_agent.gathering.domain import mail
from utility_driven_rag_agent.gathering.domain import memory
from utility_driven_rag_agent.gathering.domain import pilot


class CompiledMail(pydantic.BaseModel, frozen=True):
    """One mail a snapshot was compiled from, and the text's fingerprint."""

    message_id: str
    source_hash: str


class Snapshot(pydantic.BaseModel, frozen=True):
    """One compiled memory. Mail by id, claims oldest first, by id."""

    snapshot_id: str
    digest: str
    label: str
    mailbox: str
    compiler_version: str
    mails: tuple[CompiledMail, ...]
    claims: tuple[memory.Claim, ...]
    aliases: tuple[memory.Alias, ...]


class Info(pydantic.BaseModel, frozen=True):
    """A stored snapshot, without its content."""

    snapshot_id: str
    digest: str
    label: str
    mailbox: str
    compiler_version: str
    mail_count: int
    claim_count: int
    alias_count: int


class View(pydantic.BaseModel, frozen=True):
    """What of a snapshot can be seen at one cutoff."""

    claims: tuple[memory.Claim, ...]
    aliases: tuple[memory.Alias, ...]


def _digest(
    mailbox: str,
    compiler_version: str,
    mails: Iterable[CompiledMail],
    claims: Iterable[memory.Claim],
    aliases: Iterable[memory.Alias],
) -> str:
    lines = [f"mailbox\x1f{mailbox}", f"compiler\x1f{compiler_version}"]
    lines += [f"mail\x1f{one.message_id}\x1f{one.source_hash}" for one in mails]
    for group, rows in (("claim", claims), ("alias", aliases)):
        lines += [
            f"{group}\x1f"
            + json.dumps(row.model_dump(mode="json"), sort_keys=True)
            for row in rows
        ]
    return hashlib.sha256("\n".join(lines).encode()).hexdigest()


def make(
    *,
    label: str,
    mailbox: str,
    compiler_version: str,
    mails: Iterable[CompiledMail],
    claims: Iterable[memory.Claim],
    aliases: Iterable[memory.Alias],
) -> Snapshot:
    """Builds a snapshot in its fixed order, with its digest and id.

    The label is not part of the digest: the same content under two
    names is one snapshot.
    """
    ordered_mails = tuple(sorted(mails, key=lambda one: one.message_id))
    ordered_claims = tuple(
        sorted(claims, key=lambda claim: (claim.observed_at, claim.claim_id))
    )
    ordered_aliases = tuple(
        sorted(
            aliases,
            key=lambda alias: (
                alias.observed_at,
                alias.message_id,
                alias.route.value,
                alias.alias,
                alias.canonical,
            ),
        )
    )
    digest = _digest(
        mailbox,
        compiler_version,
        ordered_mails,
        ordered_claims,
        ordered_aliases,
    )
    return Snapshot(
        snapshot_id=f"ms-{digest[:16]}",
        digest=digest,
        label=label,
        mailbox=mailbox,
        compiler_version=compiler_version,
        mails=ordered_mails,
        claims=ordered_claims,
        aliases=ordered_aliases,
    )


def info(snapshot: Snapshot) -> Info:
    """The snapshot's header."""
    return Info(
        snapshot_id=snapshot.snapshot_id,
        digest=snapshot.digest,
        label=snapshot.label,
        mailbox=snapshot.mailbox,
        compiler_version=snapshot.compiler_version,
        mail_count=len(snapshot.mails),
        claim_count=len(snapshot.claims),
        alias_count=len(snapshot.aliases),
    )


def problems(
    snapshot: Snapshot,
    messages: Mapping[str, mail.Message],
    *,
    derived_ids: bool = True,
) -> list[str]:
    """What must be fixed before a snapshot may be stored.

    Args:
        snapshot: The snapshot.
        messages: The source mail, by id.
        derived_ids: Whether a claim's id must follow from its content,
            as a compiler makes it. False for hand-written claims.

    Returns:
        One line per problem. Empty when the snapshot is sound.
    """
    found: list[str] = []
    rebuilt = make(
        label=snapshot.label,
        mailbox=snapshot.mailbox,
        compiler_version=snapshot.compiler_version,
        mails=snapshot.mails,
        claims=snapshot.claims,
        aliases=snapshot.aliases,
    )
    if rebuilt != snapshot:
        found.append("the snapshot is not in its fixed order with its digest")
    compiled = {one.message_id: one for one in snapshot.mails}
    if len(compiled) != len(snapshot.mails):
        found.append("a mail is listed twice")
    for one in snapshot.mails:
        message = messages.get(one.message_id)
        if message is None:
            found.append(f"mail {one.message_id} is not in the mailbox")
        elif memory.source_hash(message) != one.source_hash:
            found.append(f"mail {one.message_id} changed since it was compiled")
    inside = {key: messages[key] for key in compiled if key in messages}
    by_id = {claim.claim_id: claim for claim in snapshot.claims}
    if len(by_id) != len(snapshot.claims):
        found.append("a claim id is used twice")
    for claim in snapshot.claims:
        where = f"claim {claim.claim_id}"
        if claim.mailbox != snapshot.mailbox:
            found.append(f"{where} is of mailbox {claim.mailbox}")
        if claim.compiler_version != snapshot.compiler_version:
            found.append(f"{where} is of compiler {claim.compiler_version}")
        found += [
            f"{where}: {problem}"
            for problem in pilot.claim_problems(claim, inside, by_id)
            if derived_ids or problem != pilot.ID_MISMATCH
        ]
    for alias in snapshot.aliases:
        message = inside.get(alias.message_id)
        if message is None:
            found.append(
                f"alias {alias.alias!r} comes from {alias.message_id}, "
                "which is not in the snapshot"
            )
        elif message.sent_at != alias.observed_at:
            found.append(
                f"alias {alias.alias!r} is not dated as its mail "
                f"{alias.message_id}"
            )
    return found
