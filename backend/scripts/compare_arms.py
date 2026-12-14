"""Compares two arms case by case, from their saved runs (roadmap step 3).

    make compare A=evals/results/<arm A>.json B=evals/results/<arm B>.json

A pair is one case run by both arms. The two runs must have been held
to the same mail: a comparison across different mail says nothing about
the arms, and is refused.

Per thing a case needs, it says for each arm whether the needed sentence
reached the writer, by which way (mail text, mail that quotes it, a
memory claim cited at it), whether the brief used it, and at which stage
it was lost. For an arm that read memory and whose memory did not carry
the sentence, it reads from the snapshot why not: no claim, a claim that
was not matched, one that no longer held, or one the allowance cut.

No model is asked. Needs the database when one arm read memory.

The counts are of what code can tell: that a claim states the numbers
of the needed sentence, not that it words the sentence rightly.

A run that failed stays in its pair: its case's needs count as not
reached. Two files of the same arm are told apart by their file names,
so that one side's result cannot be written over the other's.
"""

import argparse
import collections
import json
import pathlib
import sys
from typing import Any

from utility_driven_rag_agent import agent_cli
from utility_driven_rag_agent.gathering.application import (
    memory_store as memory_use,
)
from utility_driven_rag_agent.gathering.domain import arms
from utility_driven_rag_agent.gathering.domain import aspects
from utility_driven_rag_agent.gathering.domain import grading
from utility_driven_rag_agent.gathering.domain import mail
from utility_driven_rag_agent.gathering.domain import memory
from utility_driven_rag_agent.gathering.domain import memory_needs
from utility_driven_rag_agent.gathering.domain import traces
from utility_driven_rag_agent.gathering.infrastructure.postgres import (
    connection,
)
from utility_driven_rag_agent.gathering.infrastructure.postgres import (
    memory_store,
)
from utility_driven_rag_agent.runtime import settings

_ROOT = pathlib.Path(__file__).resolve().parents[2]
_OUT = _ROOT / "evals" / "compare"
_WAY = {
    aspects.Reach.SHOWN: "mail text",
    aspects.Reach.IN_OTHER_MAIL: "mail that quotes it",
    aspects.Reach.IN_MEMORY: "memory claim",
}


def _in_repo(path: str) -> pathlib.Path:
    found = pathlib.Path(path)
    return found if found.is_absolute() else _ROOT / found


def _load(path: pathlib.Path) -> dict[str, Any]:
    return json.loads(path.read_text("utf-8"))


def _trace(row: dict[str, Any]) -> traces.Trace | None:
    path = row.get("trace_path")
    if row.get("crashed") or not path:
        return None
    return traces.Trace.model_validate_json(
        agent_cli.saved_trace(path).read_text("utf-8")
    )


def side_names(saved: list[dict[str, Any]], stems: list[str]) -> list[str]:
    """One name per side, never the same twice.

    The arm, or the agent. Two files of one arm (two repetitions of
    arm D, say) would share it, and every count kept by name would
    hold the second file only: then the file name is added.
    """
    names = [str(one.get("arm") or one.get("agent")) for one in saved]
    if names[0] != names[1]:
        return names
    names = [f"{name}@{stem}" for name, stem in zip(names, stems, strict=True)]
    if names[0] != names[1]:
        return names
    return [f"{name}#{place}" for place, name in enumerate(names, start=1)]


def two_by_two(
    counts: collections.Counter[tuple[bool, bool]], first: str, second: str
) -> dict[str, int]:
    """Pairs counted four ways: both sides, one only, the other, neither.

    Raises:
        ValueError: The two sides have one name. The two "only" counts
            would then share a key, and one would be lost.
    """
    if first == second:
        raise ValueError(f"Both sides are named {first}.")
    return {
        "both": counts[(True, True)],
        f"only_{first}": counts[(True, False)],
        f"only_{second}": counts[(False, True)],
        "neither": counts[(False, False)],
    }


def _report(
    case: grading.Case,
    row: dict[str, Any],
    trace: traces.Trace | None,
    stored: dict[str, mail.Message],
) -> aspects.Report | None:
    """The report of one side. A failed run has one too: nothing reached."""
    if trace is None:
        return aspects.failed(
            case,
            str(row.get("error") or "no trace was saved"),
            unreadable=row.get("failure") == "record_unreadable",
        )
    return aspects.grade(case, trace, stored)


# A run that searched nothing: it found no mail, inside a snapshot or out.
_NO_SEARCH = ("<no search>",)


def _held_to(trace: traces.Trace) -> tuple[str, ...] | None:
    """The mail a run could find, or None for the whole mailbox.

    `_NO_SEARCH` for a run that made no search: an arm with a
    controller may plan none. Such a run says nothing on the mail it
    was held to, and found none of it.
    """
    record = trace.pipeline
    if record is None or not record.searches:
        return _NO_SEARCH
    ids = record.searches[0].eligibility.snapshot_ids
    return tuple(sorted(ids)) if ids is not None else None


def _same_mail(one: traces.Trace, other: traces.Trace) -> bool:
    """Whether two runs were held to the same mail and the same memory."""
    held = [_held_to(one), _held_to(other)]
    if _NO_SEARCH not in held and held[0] != held[1]:
        return False
    read = [
        trace.pipeline.memory.snapshot_id
        for trace in (one, other)
        if trace.pipeline is not None and trace.pipeline.memory is not None
    ]
    return len(set(read)) <= 1


class _Memory:
    """Reads from the snapshot why a slice lacks a needed sentence."""

    def __init__(
        self, config: settings.Settings, stored: dict[str, mail.Message]
    ) -> None:
        self._config = config
        self._stored = stored
        self._store: memory_store.PostgresMemoryStore | None = None

    def why(
        self,
        case: grading.Case,
        read: arms.MemoryShown,
        ids: tuple[str, ...],
    ) -> dict[str, Any]:
        """What the slice of one run holds of one needed thing."""
        if self._store is None:
            self._store = memory_store.PostgresMemoryStore(
                connection.connect(self._config.database_url, read_only=True)
            )
        scopes = (self._config.access_scope,)
        visible = self._store.view(
            read.snapshot_id,
            mailbox=self._config.mailbox_name,
            access_scopes=scopes,
            cutoff=memory.utc_second(read.cutoff),
        ).claims
        status = memory_use.states(
            self._store,
            read.snapshot_id,
            mailbox=self._config.mailbox_name,
            access_scopes=scopes,
            cutoff=read.cutoff,
        )
        reading = memory_needs.read(
            read.slice, visible, status, ids, case.quotes, self._stored
        )
        return {
            "a_claim_from_the_mail": reading.fate.value,
            "a_claim_at_the_sentence": reading.sentence_fate.value,
            "place_among_matched": reading.sentence_place,
            "matched": len(read.slice.matched_ids),
            "in_slice": len(read.slice.entries),
            "why_not": reading.loss.value if reading.loss else None,
            "read_from": reading.read_from,
            "claims_read": [claim.claim_id for claim in reading.claims_read],
        }


def _side(
    need: aspects.Need,
    case: grading.Case,
    trace: traces.Trace | None,
    reader: _Memory,
) -> dict[str, Any]:
    record = trace.pipeline if trace is not None else None
    side: dict[str, Any] = {
        "reached": need.reach in _WAY,
        "way": _WAY.get(need.reach),
        "reach": need.reach.value,
        "sentence_in_mail_shown": need.via_mail,
        "memory_shown": need.memory.value if need.memory else None,
        "used": need.used,
        "lost_at": need.lost_at.value if need.lost_at else None,
        "detail": need.detail,
    }
    if (
        record is not None
        and record.memory is not None
        and record.writer_input is not None
    ):
        side["memory"] = reader.why(case, record.memory, need.message_ids)
    return side


def _told(side: dict[str, Any]) -> str:
    if side["reached"]:
        text = f"reached as {side['way']}"
        text += ", used" if side["used"] else ", not used"
    else:
        text = f"not reached ({side['reach']})"
    why = side.get("memory", {}).get("why_not")
    if why and side["memory_shown"] != "claim_at_the_sentence":
        place = side["memory"]["place_among_matched"]
        text += f"; memory: {why}"
        if place:
            text += (
                f", place {place} of {side['memory']['matched']} matched, "
                f"{side['memory']['in_slice']} shown"
            )
    return text


def main() -> None:
    """Pairs the runs of two results files and prints each pair."""
    parser = argparse.ArgumentParser(prog="compare", description=__doc__)
    parser.add_argument("first", type=pathlib.Path)
    parser.add_argument("second", type=pathlib.Path)
    parser.add_argument(
        "--label",
        help="Added to the report's file name, to keep an earlier report.",
    )
    arguments = parser.parse_args()
    config = settings.load()
    paths = [_in_repo(str(arguments.first)), _in_repo(str(arguments.second))]
    saved = [_load(path) for path in paths]
    names = side_names(saved, [path.stem for path in paths])
    # The 17 development cases, unless the files are of a later set.
    case_set = saved[0].get("case_set")
    if case_set not in (agent_cli.HELD_OUT, agent_cli.DEV_EXTRA):
        case_set = agent_cli.ALL_CASES
    cases = {
        case.case_id: case for case in agent_cli.load_cases(config, case_set)
    }
    stored = agent_cli.stored_mail(config)
    reader = _Memory(config, stored)
    rows = [{row["case_id"]: row for row in one["results"]} for one in saved]

    settings_differ = [
        key
        for key in ("model", "embed_model", "ceilings", "case_set", "snapshot")
        if saved[0].get(key) != saved[1].get(key)
    ]
    pairs: list[dict[str, Any]] = []
    unpaired: list[str] = []
    mail_differs: list[str] = []
    for case_id, case in cases.items():
        given = [one.get(case_id) for one in rows]
        if given[0] is None or given[1] is None:
            unpaired.append(case_id)
            continue
        both: list[dict[str, Any]] = [given[0], given[1]]
        # None for a run that failed: it stays in the pair, with
        # nothing delivered.
        loaded = [_trace(row) for row in both]
        if any(
            trace is None and not row.get("crashed")
            for row, trace in zip(both, loaded, strict=True)
        ):
            # A row of a run that ended, and no trace to read it from.
            unpaired.append(case_id)
            continue
        if (
            loaded[0] is not None
            and loaded[1] is not None
            and not _same_mail(loaded[0], loaded[1])
        ):
            mail_differs.append(case_id)
            continue
        one_report = _report(case, both[0], loaded[0], stored)
        other_report = _report(case, both[1], loaded[1], stored)
        if one_report is None or other_report is None:
            unpaired.append(case_id)
            continue
        needs = [
            {
                "role": first.role.value,
                "message_ids": list(first.message_ids),
                names[0]: _side(first, case, loaded[0], reader),
                names[1]: _side(second, case, loaded[1], reader),
            }
            for first, second in zip(
                one_report.needs, other_report.needs, strict=True
            )
        ]
        pairs.append(
            {
                "case_id": case_id,
                "passed": {
                    name: bool(row and row["passed"])
                    for name, row in zip(names, both, strict=True)
                },
                "stop_reason": {
                    name: trace.run.stop_reason.value
                    if trace is not None
                    else "run_failed"
                    for name, trace in zip(names, loaded, strict=True)
                },
                "needs": needs,
            }
        )

    if mail_differs:
        print(
            "REFUSED: the two arms were not held to the same mail for "
            f"{', '.join(mail_differs)}. Run both on one SNAPSHOT."
        )
        sys.exit(2)

    first, second = names
    print(f"{first}: {paths[0].relative_to(_ROOT)}")
    print(f"{second}: {paths[1].relative_to(_ROOT)}")
    if settings_differ:
        print(f"NOTE  the two files differ in: {', '.join(settings_differ)}")
    print()
    for pair in pairs:
        marks = "  ".join(
            f"{name} {'PASS' if pair['passed'][name] else 'FAIL'}"
            for name in names
        )
        print(f"{pair['case_id']:<4} {marks}")
        for need in pair["needs"]:
            print(f"       {need['role']} {need['message_ids'][0]}")
            for name in names:
                print(f"         {name}: {_told(need[name])}")
    every = [need for pair in pairs for need in pair["needs"]]
    reached = collections.Counter(
        (need[first]["reached"], need[second]["reached"]) for need in every
    )
    used = collections.Counter(
        (need[first]["used"], need[second]["used"]) for need in every
    )
    used_seen = collections.Counter(
        (
            need[first]["used"] and need[first]["reached"],
            need[second]["used"] and need[second]["reached"],
        )
        for need in every
    )
    passed = collections.Counter(
        (pair["passed"][first], pair["passed"][second]) for pair in pairs
    )
    # A case can pass on a citation of the needed mail while the needed
    # sentence never reached the writer. Named, so a pass is not read
    # as more than it is.
    unseen = {
        name: [
            pair["case_id"]
            for pair in pairs
            if pair["passed"][name]
            and any(
                need["role"] == aspects.Role.NEEDED.value
                and not need[name]["reached"]
                for need in pair["needs"]
            )
        ]
        for name in names
    }

    def table(counts: collections.Counter[tuple[bool, bool]]) -> dict[str, int]:
        return two_by_two(counts, first, second)

    summary = {
        "pairs": len(pairs),
        "needed_things": len(every),
        "needed_sentence_reached_the_writer": table(reached),
        "needed_thing_used_by_the_brief": table(used),
        "used_with_its_sentence_shown": table(used_seen),
        "case_passed": table(passed),
        "passed_without_the_needed_sentence_shown": unseen,
        f"reached_by_way_{second}": dict(
            collections.Counter(
                need[second]["way"] for need in every if need[second]["reached"]
            )
        ),
        f"why_memory_lacks_the_sentence_{second}": dict(
            collections.Counter(
                need[second]["memory"]["why_not"]
                for need in every
                if "memory" in need[second]
                and need[second]["memory"]["why_not"]
            )
        ),
    }
    print()
    for key, value in summary.items():
        print(f"{key}: {value}")
    if unpaired:
        print(f"not paired (no row or no trace): {', '.join(unpaired)}")

    _OUT.mkdir(parents=True, exist_ok=True)
    suffix = f"-{arguments.label}" if arguments.label else ""
    out = _OUT / f"{paths[0].stem}__{paths[1].stem}{suffix}.json"
    out.write_text(
        json.dumps(
            {
                "arms": names,
                "results": [str(path.relative_to(_ROOT)) for path in paths],
                "snapshot": saved[1].get("snapshot"),
                "memory_tokens": saved[1].get("memory_tokens"),
                "settings_that_differ": settings_differ,
                "not_paired": unpaired,
                "summary": summary,
                "pairs": pairs,
            },
            indent=2,
        )
        + "\n",
        "utf-8",
    )
    print(f"report  {out.relative_to(_ROOT)}")


if __name__ == "__main__":
    main()
