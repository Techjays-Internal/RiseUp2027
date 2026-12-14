"""Review sheets for cases, and the split into development and held out.

    make review-sheet    the 17 development cases, for the owner to mark
    make review-new      check new cases and write their sheet (sealed)
    make review-split    put the accepted new cases into their split
    make review-status   counts, and whether the files are as recorded

The 17 development cases are open: their sheet is
`evals/review/development.md`.

New cases are sealed. They live in `evals/held_out/`, which nobody
building or tuning the arms may read. So for new cases this script
prints counts and fingerprints only: no case id, no mail id, no text.
Details that a reviewer needs go into files inside the sealed folder.
`evals/REVIEW_PROCESS.md` has the whole process.

Writing a sheet again keeps the boxes already ticked.
"""

import argparse
import collections
import dataclasses
import datetime
import hashlib
import json
import pathlib
import sys
from typing import Any

import pydantic

from utility_driven_rag_agent import agent_cli
from utility_driven_rag_agent.gathering.application import case_review
from utility_driven_rag_agent.gathering.domain import grading
from utility_driven_rag_agent.gathering.domain import review_sheets
from utility_driven_rag_agent.gathering.domain import splits
from utility_driven_rag_agent.gathering.infrastructure import jsonl_mailbox
from utility_driven_rag_agent.runtime import settings

_ROOT = pathlib.Path(__file__).resolve().parents[2]
SHEET = _ROOT / "evals" / "review" / "development.md"
# The earlier sheet of the five search-hard cases. Its ticks are taken
# over once, when the sheet of all 17 is first written.
EARLIER_SHEET = _ROOT / "evals" / "search_hard_review.md"
SEALED = _ROOT / "evals" / "held_out"
CANDIDATES = SEALED / "candidates.jsonl"
VARIANTS = SEALED / "variants.json"
NEW_SHEET = SEALED / "review.md"
PROBLEMS = SEALED / "problems.txt"
HELD_OUT = SEALED / "cases.jsonl"
# New cases that turned out related to a development case. Open.
JOINED = _ROOT / "evals" / "development_extra.jsonl"
RECORD = _ROOT / "evals" / "splits.json"


@dataclasses.dataclass(frozen=True)
class Options:
    """What the sealed commands were asked for beyond their defaults."""

    # The label of a memory snapshot. The arms can only find its mail,
    # so a new case may only name mail of it.
    snapshot: str | None = None
    # Split also the new cases no person has ticked. Never a rejected one.
    unreviewed: bool = False


_options = Options()

_INTRO = (
    "Written by `make review-sheet` from `evals/cases.jsonl` and "
    "`evals/search_hard.jsonl`. Tick boxes here. Everything else is "
    "written again on the next run, and the ticks are kept.",
    "A model wrote these cases. Each one says which earlier mail must be "
    "known to handle the trigger, and what a good brief must do. The "
    "agents are graded against exactly that.",
    "For each case, read the goal, the trigger and the mail it names, "
    "then tick one box. Accept a case when the named mail really is "
    "what someone handling the trigger would need, and the checks under "
    '"A good brief must" are fair. Reject it otherwise and say why in '
    "the same line. A wrong line that matters, a mail that is not "
    "needed, or a goal that gives the answer away are all reasons.",
)
_NEW_INTRO = (
    "SEALED. Written by `make review-new`. Nobody who builds or tunes "
    "the arms may read this file, and no agent may be given it.",
    "These are new cases. For each one, read the goal, the trigger and "
    "the mail it names, then tick one box. Only accepted cases are "
    "used. `make review-split` then puts each accepted case into "
    "development or into the held-out set by rule.",
)


def _sha(path: pathlib.Path) -> str:
    if not path.is_file():
        return ""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _marks(path: pathlib.Path) -> dict[str, review_sheets.Mark]:
    if not path.is_file():
        return {}
    return review_sheets.read_marks(path.read_text("utf-8"))


def _kinds(cases: list[grading.Case]) -> dict[str, int]:
    """How many cases test each thing. Counts only."""
    return {
        "needs earlier mail": sum(bool(c.critical_groups) for c in cases),
        "replaced mail (stale)": sum(bool(c.superseded_ids) for c in cases),
        "mail to leave out": sum(bool(c.noise_ids) for c in cases),
        "expects a gap": sum(c.expect_gap for c in cases),
        "expects a conflict": sum(c.expect_conflict for c in cases),
        "needs no lookup": sum(c.expect_no_gathering for c in cases),
    }


def _by_behaviour(cases: list[grading.Case]) -> dict[str, int]:
    return dict(sorted(collections.Counter(c.behaviour for c in cases).items()))


def _seen(
    config: settings.Settings,
) -> tuple[list[grading.Case], jsonl_mailbox.JsonlMailbox]:
    mailbox = jsonl_mailbox.JsonlMailbox(agent_cli.in_repo(config.mailbox_path))
    return agent_cli.load_cases(config), mailbox


def sheet(config: settings.Settings) -> int:
    """Writes the sheet of the 17 development cases. Returns an exit code."""
    cases, mailbox = _seen(config)
    wrong = {
        case.case_id: case_review.case_problems(case, mailbox) for case in cases
    }
    marks = _marks(EARLIER_SHEET) | _marks(SHEET)
    SHEET.parent.mkdir(parents=True, exist_ok=True)
    SHEET.write_text(
        review_sheets.render(
            "Development cases: review sheet",
            _INTRO,
            cases,
            mailbox.find,
            marks,
        ),
        "utf-8",
    )
    counts = review_sheets.counts(marks, [case.case_id for case in cases])
    print(f"{SHEET.relative_to(_ROOT)}: {len(cases)} cases, {counts}")
    for case_id, lines in wrong.items():
        for line in lines:
            print(f"  NOT WELL FORMED {case_id}: {line}")
    return 1 if any(wrong.values()) else 0


def _candidates(
    mailbox: jsonl_mailbox.JsonlMailbox, taken: set[str]
) -> tuple[list[grading.Case], list[str]]:
    """The well-formed new cases, and what is wrong with the others."""
    good: list[grading.Case] = []
    wrong: list[str] = []
    inside = _snapshot_mail()
    for path in _candidate_files():
        # The first file keeps its plain line numbers.
        file = "" if path == CANDIDATES else f"{path.name} "
        lines = path.read_text("utf-8").splitlines()
        for number, line in enumerate(lines, start=1):
            if not line.strip():
                continue
            where = f"{file}line {number}"
            try:
                case = grading.Case.model_validate_json(line)
            except pydantic.ValidationError as problem:
                wrong.append(f"{where}: does not parse: {problem}")
                continue
            found = case_review.case_problems(case, mailbox)
            if inside is not None:
                named = (case.trigger_id, *case_review.named_ids(case))
                found += [
                    f"{one} is not mail of snapshot {_options.snapshot}"
                    for one in named
                    if one not in inside
                ]
            if case.case_id in taken:
                found.append("the case_id is already used")
            taken.add(case.case_id)
            if found:
                wrong += [f"{where} ({case.case_id}): {one}" for one in found]
            else:
                good.append(case)
    return good, wrong


def _candidate_files() -> list[pathlib.Path]:
    """Every file of new cases: `candidates.jsonl`, then one per writer."""
    files = [CANDIDATES] if CANDIDATES.is_file() else []
    return files + sorted(SEALED.glob("candidates-*.jsonl"))


def _snapshot_mail() -> set[str] | None:
    """The mail of the snapshot the new cases are held to, if one is."""
    if _options.snapshot is None:
        return None
    manifest = _ROOT / "evals" / "snapshots" / f"{_options.snapshot}.json"
    return set(json.loads(manifest.read_text("utf-8"))["mail_ids"])


def _votes() -> dict[str, list[str]]:
    """What the second readers said of each new case: keep or drop.

    A second reader writes `crosscheck-<n>.json` into the sealed folder,
    as `{"case id": "keep"}` or `"drop"`.
    """
    votes: dict[str, list[str]] = {}
    for path in sorted(SEALED.glob("crosscheck-*.json")):
        for case_id, vote in json.loads(path.read_text("utf-8")).items():
            votes.setdefault(case_id, []).append(str(vote))
    return votes


def _stands(case_id: str, votes: dict[str, list[str]]) -> bool:
    """Whether a second reader kept the case and none dropped it."""
    said = votes.get(case_id, [])
    return "keep" in said and "drop" not in said


def _variants() -> dict[str, str]:
    if not VARIANTS.is_file():
        return {}
    return dict(json.loads(VARIANTS.read_text("utf-8")))


def new_sheet(config: settings.Settings) -> int:
    """Checks the new cases and writes their sealed sheet. Counts only."""
    seen, mailbox = _seen(config)
    good, wrong = _candidates(mailbox, {case.case_id for case in seen})
    SEALED.mkdir(parents=True, exist_ok=True)
    PROBLEMS.write_text("\n".join(wrong) + ("\n" if wrong else ""), "utf-8")
    marks = _marks(NEW_SHEET)
    NEW_SHEET.write_text(
        review_sheets.render(
            "New cases: review sheet (SEALED)",
            _NEW_INTRO,
            good,
            mailbox.find,
            marks,
        ),
        "utf-8",
    )
    counts = review_sheets.counts(marks, [case.case_id for case in good])
    print(
        f"new cases: {len(good)} well formed, {len(wrong)} problems "
        f"(listed in the sealed folder), review {counts}"
    )
    return 0


def _lines(cases: list[grading.Case]) -> str:
    return "".join(case.model_dump_json() + "\n" for case in cases)


def split(config: settings.Settings) -> int:
    """Splits the accepted new cases and records counts and fingerprints."""
    seen, mailbox = _seen(config)
    good, wrong = _candidates(mailbox, {case.case_id for case in seen})
    marks = _marks(NEW_SHEET)
    # Where second readers voted, a case they did not keep is left out.
    votes = _votes()
    well_formed = len(good)
    if votes:
        good = [case for case in good if _stands(case.case_id, votes)]
    division = case_review.divide(
        seen,
        good,
        mailbox,
        marks=marks,
        variant_of=_variants(),
        unreviewed=_options.unreviewed,
    )
    taken = [*division.held_out, *division.joined]
    unticked = sum(
        1
        for case in taken
        if marks.get(case.case_id, review_sheets.Mark()).status
        != review_sheets.ACCEPTED
    )
    held_out = list(division.held_out)
    joined = list(division.joined)
    SEALED.mkdir(parents=True, exist_ok=True)
    HELD_OUT.write_text(_lines(held_out), "utf-8")
    JOINED.write_text(_lines(joined), "utf-8")
    held_ids = {case.case_id for case in held_out}
    development = seen + joined
    record: dict[str, Any] = {
        "written_at": datetime.datetime.now(datetime.UTC).strftime(
            "%Y-%m-%dT%H:%M:%SZ"
        ),
        "rule": "gathering/domain/splits.py: related cases share a split, "
        "a group with a seen case is development, every other group is "
        "held out",
        "development": {
            "cases": len(development),
            "seen": len(seen),
            "joined_from_new": len(joined),
            "ids": sorted(case.case_id for case in development),
            "ids_sha256": splits.ids_digest(c.case_id for c in development),
            "review_of_seen": review_sheets.counts(
                _marks(EARLIER_SHEET) | _marks(SHEET),
                [case.case_id for case in seen],
            ),
            "kinds": _kinds(development),
            "behaviours": _by_behaviour(development),
        },
        "held_out": {
            "cases": len(held_out),
            "groups": sum(
                1 for group in division.split.groups if held_ids & set(group)
            ),
            "ids_sha256": splits.ids_digest(held_ids),
            "file_sha256": _sha(HELD_OUT),
            "kinds": _kinds(held_out),
            "behaviours": _by_behaviour(held_out),
        },
        "new_cases": {
            "well_formed": well_formed,
            "problems": len(wrong),
            "review": review_sheets.counts(
                marks, [case.case_id for case in good]
            ),
            "not_accepted": division.left_out,
            # Cases in a split that no person has accepted.
            "taken_without_a_persons_review": unticked,
            "second_reader": {
                "voted": bool(votes),
                "kept": len(good) if votes else 0,
                "not_kept": well_formed - len(good),
            },
            "held_to_snapshot": _options.snapshot,
            "candidates_sha256": _sha(CANDIDATES),
            # With several writers: one fingerprint per file, by name.
            "candidate_files_sha256": {
                path.name: _sha(path) for path in _candidate_files()
            },
            "second_reader_files_sha256": {
                path.name: _sha(path)
                for path in sorted(SEALED.glob("crosscheck-*.json"))
            },
            "sheet_sha256": _sha(NEW_SHEET),
        },
        "related_cases_in_both_splits": 0,
    }
    RECORD.write_text(json.dumps(record, indent=2) + "\n", "utf-8")
    print(
        f"development {len(development)} ({len(seen)} seen, "
        f"{len(joined)} joined), held out {len(held_out)} in "
        f"{record['held_out']['groups']} groups, "
        f"{division.left_out} new cases not accepted"
    )
    if unticked:
        print(
            f"{unticked} of the new cases in a split were not reviewed by "
            "a person"
        )
    print(f"held-out ids sha256 {record['held_out']['ids_sha256']}")
    print(f"record: {RECORD.relative_to(_ROOT)}")
    return 0


def status(config: settings.Settings) -> int:
    """Prints the review counts and checks the files against the record."""
    seen, _ = _seen(config)
    marks = _marks(EARLIER_SHEET) | _marks(SHEET)
    counts = review_sheets.counts(marks, [case.case_id for case in seen])
    print(f"development: {len(seen)} seen cases, review {counts}")
    if not RECORD.is_file():
        print("no split recorded yet: no new case has been split")
        return 0
    record = json.loads(RECORD.read_text("utf-8"))
    held = record["held_out"]
    print(
        f"split of {record['written_at']}: development "
        f"{record['development']['cases']}, held out {held['cases']}"
    )
    same = _sha(HELD_OUT) == held["file_sha256"]
    print(f"held-out file as recorded: {'yes' if same else 'NO'}")
    return 0 if same else 1


_COMMANDS = {"sheet": sheet, "new": new_sheet, "split": split, "status": status}


def main() -> None:
    """Runs one command. Sealed commands never print what they read."""
    parser = argparse.ArgumentParser(prog="review_cases", description=__doc__)
    parser.add_argument("command", choices=sorted(_COMMANDS))
    parser.add_argument(
        "--snapshot",
        help="A new case may only name mail of this memory snapshot.",
    )
    parser.add_argument(
        "--unreviewed",
        action="store_true",
        help=(
            "split: also take the new cases no person has ticked yet. "
            "The record says how many."
        ),
    )
    arguments = parser.parse_args()
    global _options  # noqa: PLW0603
    _options = Options(
        snapshot=arguments.snapshot, unreviewed=arguments.unreviewed
    )
    config = settings.load()
    sealed = arguments.command in ("new", "split")
    try:
        code = _COMMANDS[arguments.command](config)
    except Exception as problem:
        if not sealed:
            raise
        # The message may name a sealed case. It goes into the sealed
        # folder, and only the kind of error is printed.
        SEALED.mkdir(parents=True, exist_ok=True)
        (SEALED / "error.txt").write_text(f"{problem!r}\n", "utf-8")
        print(
            f"FAILED with {type(problem).__name__}. The message is in the "
            "sealed folder (error.txt)."
        )
        code = 2
    sys.exit(code)


if __name__ == "__main__":
    main()
