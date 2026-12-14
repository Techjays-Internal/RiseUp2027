"""Freezes a part of the mailbox with its compiled memory (roadmap step 2).

    make snapshot-plan                      which mails, and why each
    make compile PLAN=evals/snapshots/dev-500-v7.plan.json
    make snapshot-freeze                    store the memory, write the manifest
    make snapshot-check                     prove what the manifest claims
    make snapshot-load FILE=...             put a saved snapshot in a database

A development snapshot is a few hundred mails picked once by the rules of
`gathering/domain/subsets.py`, and the claims compiled from exactly
these mails. Search and memory are then both held to these mails.

`plan` writes `evals/snapshots/<label>.plan.json`. A plan that exists is
never replaced: it is recomputed and compared. With `SAME_AS=<label>` a
new plan takes the mails of an older one, for the present compiler: a
snapshot is of one compiler version, and a changed compiler means a new
label over the same mails.

`freeze` needs every mail of the plan compiled. It stores the snapshot in
the database, saves a copy under `MEMORY_PATH/snapshots/` and writes the
manifest `evals/snapshots/<label>.json`: ids, scope, compiler version and
digest. A frozen snapshot is never replaced either.

`check` reads the snapshot back and reports, per check, pass or fail. It
needs the database and the embedding model (for the search queries), and
no chat model. Its report holds ids and counts and no mail text.
"""

import argparse
import asyncio
import collections
from collections.abc import Iterator, Mapping, Sequence
import contextlib
import datetime
import hashlib
import json
import pathlib
import sys
from typing import Any
import uuid

import psycopg
from psycopg import conninfo
from psycopg import sql

from utility_driven_rag_agent import agent_cli
from utility_driven_rag_agent.gathering.application import compilation
from utility_driven_rag_agent.gathering.application import extraction
from utility_driven_rag_agent.gathering.application import gathering_service
from utility_driven_rag_agent.gathering.application import ingestion
from utility_driven_rag_agent.gathering.application import (
    memory_store as memory_use,
)
from utility_driven_rag_agent.gathering.application import pipeline
from utility_driven_rag_agent.gathering.domain import budgets
from utility_driven_rag_agent.gathering.domain import grading
from utility_driven_rag_agent.gathering.domain import mail
from utility_driven_rag_agent.gathering.domain import memory
from utility_driven_rag_agent.gathering.domain import memory_needs
from utility_driven_rag_agent.gathering.domain import retrieval
from utility_driven_rag_agent.gathering.domain import snapshots
from utility_driven_rag_agent.gathering.domain import spans
from utility_driven_rag_agent.gathering.domain import subsets
from utility_driven_rag_agent.gathering.infrastructure import case_files
from utility_driven_rag_agent.gathering.infrastructure import compile_files
from utility_driven_rag_agent.gathering.infrastructure import jsonl_mailbox
from utility_driven_rag_agent.gathering.infrastructure import reference_search
from utility_driven_rag_agent.gathering.infrastructure.postgres import (
    connection,
)
from utility_driven_rag_agent.gathering.infrastructure.postgres import (
    mail_store,
)
from utility_driven_rag_agent.gathering.infrastructure.postgres import (
    memory_store,
)
from utility_driven_rag_agent.gathering.infrastructure.postgres import (
    migrations,
)
from utility_driven_rag_agent.gathering.infrastructure.postgres import search
from utility_driven_rag_agent.runtime import settings

_ROOT = pathlib.Path(__file__).resolve().parents[2]
_OUT = _ROOT / "evals" / "snapshots"
# The development cases: the 12 golden ones and the 5 search-hard ones.
_CASE_FILES = (
    _ROOT / "evals" / "cases.jsonl",
    _ROOT / "evals" / "search_hard.jsonl",
)
LIMIT = 500
# Decides which mails fill the places the rules leave. Fixed.
SEED = 20261218
FAR = "9999-12-31T23:59:59Z"


def _now() -> str:
    return f"{datetime.datetime.now(datetime.UTC):%Y-%m-%dT%H:%M:%SZ}"


def _write(path: pathlib.Path, content: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(content, indent=2) + "\n", "utf-8")


def _shown(path: pathlib.Path) -> str:
    return str(path.relative_to(_ROOT))


def _messages(config: settings.Settings) -> dict[str, mail.Message]:
    mailbox = jsonl_mailbox.JsonlMailbox(agent_cli.in_repo(config.mailbox_path))
    return {message.id: message for message in mailbox.all_messages()}


def _cases() -> list[grading.Case]:
    return [
        case for path in _CASE_FILES for case in case_files.load_cases(path)
    ]


def _named(cases: Sequence[grading.Case]) -> set[str]:
    """Every mail the cases name: trigger, evidence, replaced, noise."""
    found: set[str] = set()
    for case in cases:
        found.add(case.trigger_id)
        found.update(case.critical_ids)
        found.update(case.superseded_ids)
        found.update(case.noise_ids)
        for group in case.critical_groups:
            found.update(group)
    return found


def _compile_store(config: settings.Settings) -> compile_files.FileCompileStore:
    return compile_files.FileCompileStore(agent_cli.in_repo(config.memory_path))


def _plan_path(label: str) -> pathlib.Path:
    return _OUT / f"{label}.plan.json"


def _manifest_path(label: str) -> pathlib.Path:
    return _OUT / f"{label}.json"


def _read(path: pathlib.Path, what: str) -> dict[str, Any]:
    if not path.is_file():
        sys.exit(f"No {what} at {_shown(path)}.")
    return json.loads(path.read_text("utf-8"))


def _subset(
    plan: dict[str, Any], messages: dict[str, mail.Message]
) -> subsets.Subset:
    """Works a plan out again from the inputs it recorded."""
    return subsets.development(
        list(messages.values()),
        case_ids=plan["case_mail_ids"],
        compiled_ids=plan["compiled_at_plan"],
        history_patterns=plan["history_patterns"],
        limit=plan["limit"],
        seed=plan["seed"],
    )


# --- plan -----------------------------------------------------------------


# The development snapshot of the present compiler. `dev-500` and
# `dev-500-v5` are the same 500 mails under `gemma-claims-4` and
# `gemma-claims-5`, each kept as it was reviewed. No snapshot was made
# under `gemma-claims-6`: its rules were tightened before its compile
# ended.
LABEL = "dev-500-v7"


def _same_mails(
    arguments: argparse.Namespace, messages: dict[str, mail.Message]
) -> None:
    """Writes a plan with the mails of another plan, for this compiler.

    A snapshot is of one compiler version. When the compiler changes,
    the same mails are compiled again and frozen under a new label, so
    the two memories differ in the compiler and in nothing else.
    """
    other = _read(_plan_path(arguments.same_as), "plan")
    again = _subset(other, messages)
    if subsets.ids_digest(again.ids) != other["ids_sha256"]:
        sys.exit(f"The plan {arguments.same_as} no longer works out the same.")
    path = _plan_path(arguments.label)
    _write(
        path,
        other
        | {
            "label": arguments.label,
            "made_at": _now(),
            "compiler_version": extraction.COMPILER_VERSION,
            "same_mails_as": {
                "label": arguments.same_as,
                "compiler_version": other["compiler_version"],
                "ids_sha256": other["ids_sha256"],
            },
        },
    )
    print(f"plan               {_shown(path)}")
    print(f"mails              {len(other['members'])}, as {arguments.same_as}")
    print(f"ids sha256         {other['ids_sha256']}")
    print(f"compiler           {extraction.COMPILER_VERSION}")


def _plan(arguments: argparse.Namespace) -> None:
    config = settings.load()
    messages = _messages(config)
    path = _plan_path(arguments.label)
    if arguments.same_as and not path.is_file():
        _same_mails(arguments, messages)
        return
    if path.is_file():
        plan = _read(path, "plan")
        again = _subset(plan, messages)
        same = subsets.ids_digest(again.ids) == plan["ids_sha256"]
        print(f"plan               {_shown(path)} exists, not replaced")
        print(f"mails              {len(plan['members'])}")
        print(f"works out the same {'yes' if same else 'NO'}")
        if not same:
            sys.exit(1)
        return
    cases = _cases()
    version = extraction.COMPILER_VERSION
    saved = compilation.latest(_compile_store(config).extracted(version))
    compiled = sorted(key for key, one in saved.items() if not one.failed)
    named = sorted(_named(cases))
    subset = subsets.development(
        list(messages.values()),
        case_ids=named,
        compiled_ids=compiled,
        history_patterns=subsets.A1_E1_HISTORY,
        limit=arguments.limit,
        seed=SEED,
    )
    _write(
        path,
        {
            "label": arguments.label,
            "made_at": _now(),
            "mailbox": config.mailbox_name,
            "access_scope": config.access_scope,
            "mailbox_messages": len(messages),
            "rules": "gathering/domain/subsets.py",
            "limit": subset.limit,
            "seed": subset.seed,
            "history_patterns": list(subset.history_patterns),
            "cases": [case.case_id for case in cases],
            "case_mail_ids": named,
            "compiler_version": version,
            "compiled_at_plan": compiled,
            "taken_by": subset.taken_by(),
            "wanted_by": subset.wanted_by(),
            "ids_sha256": subsets.ids_digest(subset.ids),
            "members": [
                member.model_dump(mode="json") for member in subset.members
            ],
        },
    )
    print(f"plan               {_shown(path)}")
    print(f"mails              {len(subset.members)} of {len(messages)}")
    for reason, count in subset.taken_by().items():
        print(
            f"  {reason:<16} {count:>4} (wanted by this rule: "
            f"{subset.wanted_by()[reason]})"
        )
    print(f"already compiled   {len(set(subset.ids) & set(compiled))}")
    print(f"still to compile   {len(set(subset.ids) - set(compiled))}")
    print(f"ids sha256         {subsets.ids_digest(subset.ids)}")


# --- freeze ---------------------------------------------------------------


def _export_path(config: settings.Settings, snapshot_id: str) -> pathlib.Path:
    folder = agent_cli.in_repo(config.memory_path) / "snapshots"
    return folder / f"{snapshot_id}.json"


def _repeats(snapshot: snapshots.Snapshot) -> int:
    """Claims that say what another claim says, in the same words."""
    said = collections.Counter(
        (
            claim.kind,
            memory.canonical_text(claim.text),
            claim.valid_from,
            claim.valid_to,
        )
        for claim in snapshot.claims
    )
    return sum(count - 1 for count in said.values())


def _counts(snapshot: snapshots.Snapshot) -> dict[str, Any]:
    with_claims = {
        span.message_id for claim in snapshot.claims for span in claim.sources
    }
    return {
        "mails": len(snapshot.mails),
        "mails_without_claims": len(snapshot.mails) - len(with_claims),
        "claims": len(snapshot.claims),
        "claims_by_kind": dict(
            sorted(
                collections.Counter(
                    claim.kind.value for claim in snapshot.claims
                ).items()
            )
        ),
        "claims_by_label": dict(
            sorted(
                collections.Counter(
                    claim.label.value for claim in snapshot.claims
                ).items()
            )
        ),
        "sources": sum(len(claim.sources) for claim in snapshot.claims),
        "supersedes_links": sum(
            len(claim.supersedes) for claim in snapshot.claims
        ),
        "cancels_links": sum(len(claim.cancels) for claim in snapshot.claims),
        "aliases": len(snapshot.aliases),
        "repeats_in_the_same_words": _repeats(snapshot),
    }


def _link_state(
    config: settings.Settings,
    saved: Sequence[extraction.Compiled],
    store: compile_files.FileCompileStore,
) -> compilation.LinkState:
    """Whether every change among these mails was asked about. No model."""
    return compilation.link_state(
        extraction.COMPILER_VERSION,
        saved,
        store.links(extraction.COMPILER_VERSION),
        agent_cli.build_compiler(config),
    )


def _links_told(links: compilation.LinkState) -> dict[str, int]:
    return {
        "claims_marked_as_a_change": links.marked,
        "with_earlier_claims_to_choose_from": links.with_candidates,
        "open": len(links.open),
        "failed": len(links.failed),
        "stray": len(links.stray),
    }


def _freeze(arguments: argparse.Namespace) -> None:
    config = settings.load()
    plan = _read(_plan_path(arguments.label), "plan")
    messages = _messages(config)
    ids = [member["message_id"] for member in plan["members"]]
    version = extraction.COMPILER_VERSION
    if plan["compiler_version"] != version:
        sys.exit(
            f"The plan is for compiler {plan['compiler_version']}, "
            f"the code is {version}."
        )
    store = _compile_store(config)
    saved = compilation.latest(store.extracted(version))
    missing = [key for key in ids if key not in saved]
    failed = [key for key in ids if key in saved and saved[key].failed]
    stale = [
        key
        for key in ids
        if key in saved
        and saved[key].source_hash != memory.source_hash(messages[key])
    ]
    if missing or failed or stale:
        print(f"not compiled       {len(missing)} {missing[:5]}")
        print(f"reading failed     {len(failed)} {failed[:5]}")
        print(f"mail changed       {len(stale)} {stale[:5]}")
        sys.exit(
            "Not frozen. Compile the plan first: "
            f"make compile PLAN={_shown(_plan_path(arguments.label))}"
        )
    links = _link_state(config, [saved[key] for key in ids], store)
    if not links.settled:
        print(f"links open         {len(links.open)} {list(links.open[:5])}")
        sys.exit(
            "Not frozen. A claim marked as a change has earlier claims to "
            "choose from and no answer for exactly those. Compile the plan "
            f"again: make compile PLAN={_shown(_plan_path(arguments.label))}"
        )
    compiled = compilation.assemble(
        version, [saved[key] for key in ids], store.links(version)
    )
    snapshot = memory_use.from_compiled(
        compiled, messages, label=arguments.label, mailbox=config.mailbox_name
    )
    path = _manifest_path(arguments.label)
    if path.is_file():
        frozen = _read(path, "manifest")
        if frozen["snapshot_id"] != snapshot.snapshot_id:
            sys.exit(
                f"{_shown(path)} froze {frozen['snapshot_id']}. The compiled "
                f"memory now gives {snapshot.snapshot_id}. Nothing changed: "
                "a frozen snapshot is not replaced. Use another label."
            )
    try:
        database = connection.connect(config.database_url)
    except connection.DatabaseUnavailableError as error:
        sys.exit(str(error))
    with database:
        try:
            new = memory_use.store_snapshot(
                memory_store.PostgresMemoryStore(database), snapshot, messages
            )
        except memory_use.InvalidSnapshotError as error:
            for problem in error.problems[:20]:
                print(f"  {problem}")
            sys.exit(f"Not frozen: {len(error.problems)} problems.")
    export = _export_path(config, snapshot.snapshot_id)
    export.parent.mkdir(parents=True, exist_ok=True)
    text = snapshot.model_dump_json(indent=1) + "\n"
    if not export.is_file():
        export.write_text(text, "utf-8")
    scopes = sorted({claim.access_scope for claim in snapshot.claims})
    if not path.is_file():
        _write(
            path,
            {
                "label": arguments.label,
                "snapshot_id": snapshot.snapshot_id,
                "digest": snapshot.digest,
                "frozen_at": _now(),
                "mailbox": snapshot.mailbox,
                "access_scopes": scopes,
                "compiler_version": snapshot.compiler_version,
                "plan": {
                    "file": _shown(_plan_path(arguments.label)),
                    "ids_sha256": plan["ids_sha256"],
                    "limit": plan["limit"],
                    "taken_by": plan["taken_by"],
                },
                "counts": _counts(snapshot),
                "links": _links_told(links),
                "compile_store": {
                    "folder": _shown(store.folder(version)),
                    "mails_stored": len(saved),
                    "mails_outside_the_plan": len(set(saved) - set(ids)),
                },
                "export": {
                    "file": _shown(export),
                    "sha256": hashlib.sha256(export.read_bytes()).hexdigest(),
                },
                "database": connection.described(config.database_url),
                "mail_ids_sha256": subsets.ids_digest(
                    one.message_id for one in snapshot.mails
                ),
                "mail_ids": [one.message_id for one in snapshot.mails],
            },
        )
    counts = _counts(snapshot)
    print(f"snapshot           {snapshot.snapshot_id}")
    print(f"digest             {snapshot.digest}")
    print(f"stored             {'now' if new else 'was stored already'}")
    print(
        f"mails              {counts['mails']} "
        f"({counts['mails_without_claims']} with no claim)"
    )
    print(f"claims             {counts['claims']} {counts['claims_by_kind']}")
    print(
        f"links              {counts['supersedes_links']} replace, "
        f"{counts['cancels_links']} withdraw"
    )
    print(
        f"link questions     {links.marked} claims marked as a change, "
        f"{links.with_candidates} with earlier claims to choose from, "
        f"{len(links.open)} open"
    )
    print(f"aliases            {counts['aliases']}")
    print(f"scopes             {scopes}")
    print(f"manifest           {_shown(path)}")
    print(f"copy               {_shown(export)}")


# --- load -----------------------------------------------------------------


def _load(arguments: argparse.Namespace) -> None:
    config = settings.load()
    messages = _messages(config)
    snapshot = snapshots.Snapshot.model_validate_json(
        pathlib.Path(arguments.file).read_text("utf-8")
    )
    try:
        database = connection.connect(config.database_url)
    except connection.DatabaseUnavailableError as error:
        sys.exit(str(error))
    with database:
        try:
            new = memory_use.store_snapshot(
                memory_store.PostgresMemoryStore(database), snapshot, messages
            )
        except memory_use.InvalidSnapshotError as error:
            for problem in error.problems[:20]:
                print(f"  {problem}")
            sys.exit(f"Not loaded: {len(error.problems)} problems.")
    print(f"snapshot           {snapshot.snapshot_id}")
    print(f"database           {connection.described(config.database_url)}")
    print(f"stored             {'now' if new else 'was stored already'}")


# --- check ----------------------------------------------------------------


class _Report:
    """Collects checks. A check passes or fails, with what was counted."""

    def __init__(self) -> None:
        self.checks: list[dict[str, Any]] = []

    def add(self, name: str, passed: bool, **numbers: Any) -> None:
        self.checks.append({"name": name, "passed": passed, **numbers})
        shown = "  ".join(f"{key}={value}" for key, value in numbers.items())
        print(f"{'OK  ' if passed else 'FAIL'}  {name}  {shown}", flush=True)

    @property
    def passed(self) -> bool:
        return all(check["passed"] for check in self.checks)


@contextlib.contextmanager
def _scratch(url: str) -> Iterator[str]:
    """A new empty database on the same server, dropped afterwards."""
    name = f"snapshot_check_{uuid.uuid4().hex[:10]}"
    with psycopg.connect(url, autocommit=True) as admin:
        admin.execute(
            sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name))
        )
        try:
            yield conninfo.make_conninfo(url, dbname=name)
        finally:
            admin.execute(
                sql.SQL("DROP DATABASE {} WITH (FORCE)").format(
                    sql.Identifier(name)
                )
            )


def _in_order(entries: Sequence[memory.SliceEntry]) -> bool:
    """Most routes first, then newest, then lowest id."""
    for first, second in zip(entries, entries[1:], strict=False):
        one = (-len(first.routes), first.claim.observed_at)
        two = (-len(second.routes), second.claim.observed_at)
        if one[0] != two[0]:
            if one[0] > two[0]:
                return False
        elif one[1] != two[1]:
            if one[1] < two[1]:
                return False
        elif first.claim.claim_id >= second.claim.claim_id:
            return False
    return True


def _before(
    snapshot: snapshots.Snapshot, cutoff: str, messages: dict[str, mail.Message]
) -> snapshots.Snapshot:
    """The snapshot as it would be if no mail from the cutoff on existed."""
    early = {
        one.message_id
        for one in snapshot.mails
        if messages[one.message_id].sent_at < cutoff
    }
    return snapshots.make(
        label=f"before-{cutoff}",
        mailbox=snapshot.mailbox,
        compiler_version=snapshot.compiler_version,
        mails=[one for one in snapshot.mails if one.message_id in early],
        claims=[
            claim
            for claim in snapshot.claims
            if all(span.message_id in early for span in claim.sources)
        ],
        aliases=[
            alias for alias in snapshot.aliases if alias.message_id in early
        ],
    )


class _Checker:
    """Everything one check run needs, and the checks themselves."""

    def __init__(
        self,
        config: settings.Settings,
        manifest: dict[str, Any],
        plan: dict[str, Any],
    ) -> None:
        self.config = config
        self.manifest = manifest
        self.plan = plan
        self.messages = _messages(config)
        self.cases = _cases()
        self.key: str = manifest["snapshot_id"]
        self.ids: tuple[str, ...] = tuple(manifest["mail_ids"])
        self.scopes = (config.access_scope,)
        self.allowance = budgets.Ceilings().evidence_tokens
        self.ignored = agent_cli.ignored_keys(config)
        self.report = _Report()
        self.rows: dict[str, dict[str, Any]] = {
            case.case_id: {"case_id": case.case_id, "cutoff": case.as_of}
            for case in self.cases
        }
        self.sign_notes: list[dict[str, Any]] = []

    def slice(
        self,
        store: memory_use.MemoryStore,
        key: str,
        case: grading.Case,
        *,
        allowance: int | None = None,
    ) -> memory.Slice:
        return memory_use.event_slice(
            store,
            key,
            trigger=self.messages[case.trigger_id],
            mailbox=self.config.mailbox_name,
            access_scopes=self.scopes,
            cutoff=case.as_of,
            allowance_tokens=self.allowance if allowance is None else allowance,
            ignored=self.ignored,
        )

    def _need(
        self,
        case: grading.Case,
        found: memory.Slice,
        visible: Sequence[memory.Claim],
        status: Mapping[str, memory.ClaimStatus],
        role: str,
        ids: Sequence[str],
    ) -> dict[str, Any]:
        """What a slice holds of one thing a case needs. A measure only.

        Two counts of what is there: any claim from the mail, and a
        claim cited at the sentence the case needs. The second is the
        stricter one. Both are literal.

        And one reason when the sentence is not there, `loss`. The
        rule is `memory_needs.read`, the one a graded run is read by.
        """
        need: dict[str, Any] = {"role": role, "message_ids": list(ids)}
        if not set(ids) & set(self.ids):
            return need | {
                "fate": "not_in_the_snapshot",
                "place_among_matched": None,
                "sentence_fate": "not_in_the_snapshot",
                "sentence_place_among_matched": None,
                "loss": "not_in_the_snapshot",
                "loss_read_from": None,
                "claims_read": [],
            }
        reading = memory_needs.read(
            found, visible, status, ids, case.quotes, self.messages
        )
        return need | {
            "fate": reading.fate.value,
            "place_among_matched": reading.place,
            "sentence_fate": reading.sentence_fate.value,
            "sentence_place_among_matched": reading.sentence_place,
            "loss": reading.loss.value if reading.loss else None,
            "loss_read_from": reading.read_from,
            "claims_read": [
                {
                    "claim_id": claim.claim_id,
                    "status": status[claim.claim_id].value,
                    "valid_to": claim.valid_to,
                    "replaced_or_withdrawn_by": sorted(
                        other.claim_id
                        for other in visible
                        if claim.claim_id in (*other.supersedes, *other.cancels)
                    ),
                }
                for claim in reading.claims_read
                if claim.claim_id in status
            ],
        }

    def signs_told(self, snapshot: snapshots.Snapshot) -> None:
        """Prints the claims whose sentence changes a sign. No check."""
        found = [
            (claim.claim_id, span.message_id, figures)
            for claim in snapshot.claims
            for span in claim.sources
            if (figures := spans.other_sign(claim.text, span.quote))
        ]
        self.sign_notes = [
            {"claim_id": claim_id, "message_id": message_id, "figures": figures}
            for claim_id, message_id, figures in found
        ]
        print(
            f"NOTE  of {len(snapshot.claims)} claims, {len(found)} give a "
            "figure of their quote under another sign (read them: the "
            "sentence may say the sign in words)"
        )
        for claim_id, message_id, figures in found:
            print(f"        {claim_id} in {message_id}: {', '.join(figures)}")

    def needs_told(self) -> None:
        """Prints what the slices hold of what the cases need. No check."""
        every = [
            (case_id, need)
            for case_id, row in self.rows.items()
            for need in row.get("needs", [])
        ]
        for key, what in (
            ("fate", "a claim from the mail"),
            ("sentence_fate", "a claim cited at the needed sentence"),
        ):
            there = sum(
                1
                for _, need in every
                if need[key] == memory.Fate.IN_SLICE.value
            )
            print(
                f"NOTE  of {len(every)} things the cases need, {what} is in "
                f"the slice for {there}"
            )
        counts = collections.Counter(
            need["loss"] for _, need in every if need["loss"]
        )
        print(
            "NOTE  why the needed sentence is not in the slice: "
            f"{dict(counts.most_common())}"
        )
        for case_id, need in every:
            if not need["loss"]:
                continue
            read = ", ".join(
                one["claim_id"]
                + (f" valid to {one['valid_to']}" if one["valid_to"] else "")
                + (
                    f" replaced by {', '.join(one['replaced_or_withdrawn_by'])}"
                    if one["replaced_or_withdrawn_by"]
                    else ""
                )
                for one in need["claims_read"]
            )
            place = need["sentence_place_among_matched"]
            matched = self.rows[case_id]["memory"]["matched"]
            print(
                f"        {case_id} {need['role']} "
                f"{need['message_ids'][0]}: {need['loss']}"
                + (f", read from {need['loss_read_from']}" if read else "")
                + (f" ({read})" if read else "")
                + (f", place {place} among {matched} matched" if place else "")
                + f". The mail: {need['fate']}"
            )

    # A. The manifest, the plan, the copy and the database agree.

    def stored_as_frozen(
        self, database: connection.Connection
    ) -> snapshots.Snapshot | None:
        store = memory_store.PostgresMemoryStore(database)
        again = _subset(self.plan, self.messages)
        self.report.add(
            "the plan works out to the same mails again",
            subsets.ids_digest(again.ids) == self.plan["ids_sha256"]
            and again.ids == self.ids,
            mails=len(again.ids),
            limit=self.plan["limit"],
        )
        loaded = store.load(self.key)
        if loaded is None:
            self.report.add("the snapshot is in the database", False)
            return None
        problems = snapshots.problems(loaded, self.messages)
        self.report.add(
            "what the database holds has the frozen digest and is sound",
            loaded.digest == self.manifest["digest"] and not problems,
            claims=len(loaded.claims),
            mails=len(loaded.mails),
            aliases=len(loaded.aliases),
            problems=len(problems),
        )
        for problem in problems[:10]:
            print(f"        {problem}")
        export = _ROOT / self.manifest["export"]["file"]
        copy = snapshots.Snapshot.model_validate_json(export.read_text("utf-8"))
        self.report.add(
            "the saved copy is the same snapshot",
            copy == loaded
            and hashlib.sha256(export.read_bytes()).hexdigest()
            == self.manifest["export"]["sha256"],
        )
        # The compile store of the compiler that made this snapshot.
        version: str = self.manifest["compiler_version"]
        compile_store = _compile_store(self.config)
        saved = compilation.latest(compile_store.extracted(version))
        have = [saved[key] for key in self.ids if key in saved]
        links = _link_state(self.config, have, compile_store)
        again_memory = (
            memory_use.from_compiled(
                compilation.assemble(
                    version, have, compile_store.links(version)
                ),
                self.messages,
                label=self.manifest["label"],
                mailbox=self.config.mailbox_name,
            )
            if len(have) == len(self.ids)
            else None
        )
        self.report.add(
            "the compile store still gives this snapshot, no link open",
            again_memory is not None
            and again_memory.digest == loaded.digest
            and links.settled
            and not any(one.failed for one in have),
            mails_in_store=len(have),
            **_links_told(links),
        )
        self.report.add(
            "the counts in the manifest are the counts of the snapshot",
            _counts(loaded) == self.manifest["counts"]
            and tuple(one.message_id for one in loaded.mails) == self.ids
            and store.mail_ids(self.key) == self.ids,
        )
        row = database.execute(
            """
            SELECT
              (SELECT count(*) FROM memory_mail k
                 JOIN source_mail m USING (message_id)
                WHERE k.snapshot_id = %(key)s
                  AND k.source_hash = m.source_hash
                  AND m.mailbox = %(mailbox)s
                  AND m.access_scope = ANY(%(scopes)s)) AS mails_as_stored,
              (SELECT count(*) FROM claim_source s
                 JOIN source_mail m USING (message_id)
                WHERE s.snapshot_id = %(key)s
                  AND s.quote = substr(
                      CASE s.field WHEN 'subject' THEN m.subject
                                   WHEN 'body' THEN m.body
                                   ELSE m.quoted END,
                      s.start_at + 1, s.end_at - s.start_at)) AS exact_spans,
              (SELECT count(*) FROM claim_source
                WHERE snapshot_id = %(key)s) AS spans,
              (SELECT count(*) FROM claim c
                WHERE c.snapshot_id = %(key)s
                  AND c.observed_at = (
                      SELECT max(m.sent_at) FROM claim_source s
                        JOIN source_mail m USING (message_id)
                       WHERE s.snapshot_id = c.snapshot_id
                         AND s.claim_id = c.claim_id)) AS dated_as_source,
              (SELECT count(*) FROM claim
                WHERE snapshot_id = %(key)s) AS claims,
              (SELECT count(*) FROM claim_source s
                WHERE s.snapshot_id = %(key)s
                  AND s.message_id <> ALL(%(ids)s)) AS sources_outside
            """,
            {
                "key": self.key,
                "mailbox": self.config.mailbox_name,
                "scopes": list(self.scopes),
                "ids": list(self.ids),
            },
        ).fetchone()
        assert row is not None
        self.report.add(
            "in SQL: every mail is the stored mail, every span is its text, "
            "every claim is dated as its source, no source is outside",
            row["mails_as_stored"] == len(self.ids)
            and row["exact_spans"] == row["spans"] > 0
            and row["dated_as_source"] == row["claims"] > 0
            and row["sources_outside"] == 0,
            **row,
        )
        return loaded

    # B. Nothing a run can read lies outside the snapshot.

    async def search_stays_inside(
        self, database: connection.Connection
    ) -> None:
        reader = search.PostgresMailSearch(
            database, embedding_model=self.config.embed_model
        )
        embedder = reference_search.build_embedder(
            self.config.embed_model, self.config.ollama_base_url
        )
        inside = set(self.ids)
        totals = collections.Counter[str]()
        for case in self.cases:
            trigger = self.messages[case.trigger_id]
            query = pipeline.query_text(
                gathering_service.RunRequest(
                    trigger=trigger.id,
                    trigger_message=trigger,
                    goal=case.goal,
                    as_of=case.as_of,
                    max_steps=1,
                    time_limit_seconds=1,
                )
            )
            vector = await embedder.embed_query(query)

            def eligible(
                held: bool, case: grading.Case = case
            ) -> retrieval.Eligibility:
                return retrieval.Eligibility(
                    mailbox=self.config.mailbox_name,
                    access_scopes=self.scopes,
                    cutoff=case.as_of,
                    snapshot_ids=self.ids if held else None,
                    excluded_ids=(case.trigger_id,),
                )

            limit = retrieval.PATH_LIMIT
            words = reader.by_text(query, eligible(True), limit)
            meaning = reader.by_vector(vector, eligible(True), limit)
            merged = retrieval.fuse(
                words, meaning, limit=retrieval.FUSED_LIMIT, k=retrieval.RRF_K
            )
            found = [hit.message_id for hit in (*words, *meaning, *merged)]
            free = {
                hit.message_id
                for hit in (
                    *reader.by_text(query, eligible(False), limit),
                    *reader.by_vector(vector, eligible(False), limit),
                )
            }
            beyond = sorted(free - inside)
            fetched = reader.fetch(beyond, eligible(True))
            numbers = {
                "by_words": len(words),
                "by_meaning": len(meaning),
                "outside": sum(1 for one in found if one not in inside),
                "at_or_after_cutoff": sum(
                    1
                    for one in found
                    if self.messages[one].sent_at >= case.as_of
                ),
                "trigger_found": found.count(case.trigger_id),
                "outside_when_not_held": len(beyond),
                "outside_mail_fetched": len(fetched),
            }
            self.rows[case.case_id]["search"] = numbers
            totals.update(numbers)
        self.report.add(
            "search held to the snapshot finds nothing outside it, nothing "
            "from the cutoff on, and never the trigger",
            totals["outside"] == 0
            and totals["at_or_after_cutoff"] == 0
            and totals["trigger_found"] == 0
            and totals["outside_mail_fetched"] == 0
            and totals["by_words"] > 0
            and totals["by_meaning"] > 0,
            cases=len(self.cases),
            embed_model=self.config.embed_model,
            **totals,
        )
        self.report.add(
            "the same searches, not held, do find mail outside: the hold is "
            "what keeps it out",
            totals["outside_when_not_held"] > 0,
            outside_when_not_held=totals["outside_when_not_held"],
        )

    def memory_stays_inside(self, database: connection.Connection) -> None:
        store = memory_store.PostgresMemoryStore(database)
        inside = set(self.ids)
        outside = late = unordered = over = inactive = repeated = 0
        not_prefix = 0
        for case in self.cases:
            found = self.slice(store, self.key, case)
            status = memory_use.states(
                store,
                self.key,
                mailbox=self.config.mailbox_name,
                access_scopes=self.scopes,
                cutoff=case.as_of,
            )
            sources = [
                span.message_id
                for entry in found.entries
                for span in entry.claim.sources
            ]
            outside += sum(1 for one in sources if one not in inside)
            late += sum(
                1 for one in sources if self.messages[one].sent_at >= case.as_of
            ) + sum(
                1
                for entry in found.entries
                if entry.claim.observed_at >= case.as_of
            )
            unordered += not _in_order(found.entries)
            over += found.tokens > self.allowance
            inactive += sum(
                1
                for entry in found.entries
                if status.get(entry.claim.claim_id)
                is not memory.ClaimStatus.ACTIVE
            )
            said = [
                (
                    entry.claim.kind,
                    memory.canonical_text(entry.claim.text),
                    entry.claim.valid_from,
                    entry.claim.valid_to,
                )
                for entry in found.entries
            ]
            repeated += len(said) - len(set(said))
            half = self.slice(
                store, self.key, case, allowance=found.tokens // 2
            )
            not_prefix += (
                half.entries != found.entries[: len(half.entries)]
                or half.tokens > found.tokens // 2
                or half.matched_ids != found.matched_ids
            )
            groups = [
                any(one in group for one in sources)
                for group in case.critical_groups
            ]
            visible = store.view(
                self.key,
                mailbox=self.config.mailbox_name,
                access_scopes=self.scopes,
                cutoff=memory.utc_second(case.as_of),
            ).claims
            needs = [
                self._need(case, found, visible, status, "needed", group)
                for group in case.critical_groups
            ] + [
                self._need(case, found, visible, status, "replaced", [one])
                for one in case.superseded_ids
            ]
            self.rows[case.case_id]["needs"] = needs
            self.rows[case.case_id]["memory"] = {
                "visible_claims": len(status),
                "holding": sum(
                    1
                    for one in status.values()
                    if one is memory.ClaimStatus.ACTIVE
                ),
                "matched": len(found.matched_ids),
                "repeats_left_out": len(found.duplicate_ids),
                "in_slice": len(found.entries),
                "tokens": found.tokens,
                "source_mails": len(found.source_ids),
                "digest": found.digest,
                "critical_groups": len(groups),
                "critical_groups_with_a_claim_in_the_slice": sum(groups),
                "in_slice_at_half_the_room": len(half.entries),
            }
        self.report.add(
            "every slice comes from mail of the snapshot sent before the "
            "cutoff",
            outside == 0 and late == 0,
            cases=len(self.cases),
            sources_outside=outside,
            from_the_cutoff_on=late,
        )
        self.report.add(
            "every slice is in order, within the allowance, of claims that "
            "hold, with no repeat, and less room keeps its front",
            unordered + over + inactive + repeated + not_prefix == 0,
            allowance_tokens=self.allowance,
            out_of_order=unordered,
            over_allowance=over,
            not_holding=inactive,
            repeats=repeated,
            front_not_kept=not_prefix,
            slices_with_entries=sum(
                1 for row in self.rows.values() if row["memory"]["in_slice"]
            ),
        )

    # C. The slice rules of T05.2, on the real snapshot.

    def same_slice_for_a1_and_e1(self, database: connection.Connection) -> None:
        store = memory_store.PostgresMemoryStore(database)
        by_id = {case.case_id: case for case in self.cases}
        a1, e1 = by_id["A1"], by_id["E1"]
        first = self.slice(store, self.key, a1)
        second = self.slice(store, self.key, e1)
        self.report.add(
            "A1 and E1, one trigger with two goals, get the same slice",
            first == second and bool(first.entries) and a1.goal != e1.goal,
            entries=len(first.entries),
            tokens=first.tokens,
            digest=first.digest[:16],
        )

    def same_slice_every_time(self, url: str) -> None:
        digests: list[list[str]] = []
        for _ in range(2):
            with connection.connect(url, read_only=True) as opened:
                store = memory_store.PostgresMemoryStore(opened)
                digests.append(
                    [
                        self.slice(store, self.key, case).digest
                        for case in self.cases
                    ]
                )
        recorded = [
            self.rows[case.case_id]["memory"]["digest"] for case in self.cases
        ]
        self.report.add(
            "asking again on new connections gives the same slices",
            digests[0] == digests[1] == recorded,
            cases=len(self.cases),
            distinct_slices=len(set(recorded)),
        )

    def later_mail_changes_nothing(
        self, url: str, snapshot: snapshots.Snapshot
    ) -> None:
        """Replays each case on a memory that ends at the case's cutoff."""
        inside = [self.messages[key] for key in self.ids]
        different = unsound = with_later = 0
        later_mails = later_claims = 0
        with _scratch(url) as scratch, connection.connect(scratch) as database:
            migrations.apply(database)
            mail_store.PostgresMailSink(database).add_mail(
                [
                    ingestion.StoredMail(
                        message=message,
                        mailbox=self.config.mailbox_name,
                        access_scope=self.config.access_scope,
                        source_hash=memory.source_hash(message),
                    )
                    for message in inside
                ]
            )
            store = memory_store.PostgresMemoryStore(database)
            export = _ROOT / self.manifest["export"]["file"]
            copy = snapshots.Snapshot.model_validate_json(
                export.read_text("utf-8")
            )
            loaded_now = memory_use.store_snapshot(store, copy, self.messages)
            self.report.add(
                "the saved copy loads into an empty database as the same "
                "snapshot",
                loaded_now and store.load(self.key) == snapshot,
            )
            earlier: dict[str, snapshots.Snapshot] = {}
            for case in self.cases:
                cutoff = case.as_of
                if cutoff not in earlier:
                    cut = _before(snapshot, cutoff, self.messages)
                    unsound += bool(snapshots.problems(cut, self.messages))
                    store.save(cut)
                    earlier[cutoff] = cut
                cut = earlier[cutoff]
                whole_view = store.view(
                    self.key,
                    mailbox=self.config.mailbox_name,
                    access_scopes=self.scopes,
                    cutoff=cutoff,
                )
                cut_view = store.view(
                    cut.snapshot_id,
                    mailbox=self.config.mailbox_name,
                    access_scopes=self.scopes,
                    cutoff=cutoff,
                )
                whole = self.slice(store, self.key, case)
                short = self.slice(store, cut.snapshot_id, case)
                same = (
                    whole_view == cut_view
                    and whole.entries == short.entries
                    and whole.matched_ids == short.matched_ids
                    and whole.digest
                    == short.digest
                    == self.rows[case.case_id]["memory"]["digest"]
                )
                different += not same
                mails_after = len(snapshot.mails) - len(cut.mails)
                claims_after = len(snapshot.claims) - len(cut.claims)
                with_later += mails_after > 0
                later_mails += mails_after
                later_claims += claims_after
                self.rows[case.case_id]["later_mail"] = {
                    "mails_from_the_cutoff_on": mails_after,
                    "claims_from_the_cutoff_on": claims_after,
                    "same_eligible_claims_and_slice": same,
                }
        self.report.add(
            "a memory that ends at the cutoff gives the same eligible claims "
            "and the same slice as the whole snapshot",
            different == 0 and unsound == 0 and with_later > 0,
            cases=len(self.cases),
            cases_with_later_mail=with_later,
            later_mails_summed=later_mails,
            later_claims_summed=later_claims,
            different=different,
            cut_snapshots_with_problems=unsound,
        )


async def _check(arguments: argparse.Namespace) -> None:
    config = settings.load()
    manifest = _read(_manifest_path(arguments.label), "manifest")
    plan = _read(_plan_path(arguments.label), "plan")
    started = datetime.datetime.now(datetime.UTC)
    checker = _Checker(config, manifest, plan)
    print(f"snapshot           {manifest['snapshot_id']}")
    print(f"database           {connection.described(config.database_url)}")
    try:
        database = connection.connect(config.database_url, read_only=True)
    except connection.DatabaseUnavailableError as error:
        sys.exit(str(error))
    with database:
        loaded = checker.stored_as_frozen(database)
        if loaded is not None:
            await checker.search_stays_inside(database)
            checker.memory_stays_inside(database)
            checker.needs_told()
            checker.signs_told(loaded)
            checker.same_slice_for_a1_and_e1(database)
    if loaded is not None:
        checker.same_slice_every_time(config.database_url)
        try:
            checker.later_mail_changes_nothing(config.database_url, loaded)
        except memory_use.InvalidSnapshotError as error:
            # A snapshot that is not sound is refused by every store,
            # so the two checks that store a copy cannot be made.
            checker.report.add(
                "the saved copy loads into an empty database, and a "
                "memory that ends at the cutoff gives the same slices",
                False,
                refused=f"the snapshot is not sound: {error}",
            )
    report = checker.report
    name = f"{arguments.label}-check-{started:%Y%m%dT%H%M%SZ}.json"
    _write(
        _OUT / name,
        {
            "label": arguments.label,
            "snapshot_id": manifest["snapshot_id"],
            "digest": manifest["digest"],
            "checked_at": f"{started:%Y-%m-%dT%H:%M:%SZ}",
            "database": connection.described(config.database_url),
            "embed_model": config.embed_model,
            "allowance_tokens": checker.allowance,
            "passed": report.passed,
            "checks": report.checks,
            "cases": list(checker.rows.values()),
            "sentences_with_another_sign_than_their_quote": (
                checker.sign_notes
            ),
        },
    )
    failed = sum(1 for check in report.checks if not check["passed"])
    print()
    print(f"report             evals/snapshots/{name}")
    print(
        f"checks             {len(report.checks) - failed} passed, "
        f"{failed} failed"
    )
    if not report.passed:
        sys.exit(1)


def main() -> None:
    """Plans, freezes, loads or checks a snapshot."""
    parser = argparse.ArgumentParser(prog="memory_snapshot")
    commands = parser.add_subparsers(dest="command", required=True)
    for name, text in (
        ("plan", "Choose the mails."),
        ("freeze", "Store the compiled memory of the plan's mails."),
        ("check", "Check the frozen snapshot."),
    ):
        command = commands.add_parser(name, help=text)
        command.add_argument("--label", default=LABEL)
    commands.choices["plan"].add_argument("--limit", type=int, default=LIMIT)
    commands.choices["plan"].add_argument(
        "--same-as",
        default="",
        help="Take the mails of this plan, for the present compiler.",
    )
    load = commands.add_parser("load", help="Store a saved snapshot copy.")
    load.add_argument("file")
    arguments = parser.parse_args()
    if arguments.command == "plan":
        _plan(arguments)
    elif arguments.command == "freeze":
        _freeze(arguments)
    elif arguments.command == "load":
        _load(arguments)
    else:
        asyncio.run(_check(arguments))


if __name__ == "__main__":
    main()
