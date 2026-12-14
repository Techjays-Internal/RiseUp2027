"""Judges whether the claims of saved briefs are stated by the mail they cite.

    make judge RESULTS="evals/results/<a>.json evals/results/<b>.json"
    make judge-sheet [SIZE=18]
    make judge-agreement
    make judge-control [SIZE=20]
    make judge-repeat
    make judge-memory RESULTS=evals/results/<arm B>.json

Code checks that a brief cites only mail its writer was shown. Whether
that mail says what the claim says is a matter of reading. A local
model reads it, one claim at a time, by the rubric in
`gathering/domain/judging.py`. The owner labels a sample by the same
rubric, and the two are compared.

The judge is blind. It gets the rubric, one claim and the stored text
of the mail the claim cites. It does not get the arm, the run, the
case, the model or the place of the claim in its brief. The same claim
with the same sources from two runs is judged once.

`run` judges every claim of the given results files that has no verdict
yet under the present rubric, and prints the counts per file. It writes
`evals/judge/verdicts-<rubric>.json` and `evals/judge/origins.json`
(which claim stood where: not for the judge and not for the sheet).

`sheet` writes `evals/judge/labels.md` for the owner: a fixed draw of
claims with their mail and three boxes each. It shows no verdict and no
origin. Ticks already made are kept.

`agreement` compares the owner's ticks with the judge's verdicts and
writes `evals/judge/agreement.json`.

`control` asks the judge about claims made wrong on purpose from claims
it called supported: the same claim against another mail, and the same
mail with a number of the claim changed. It says how many the judge
noticed, and writes `evals/judge/control-<rubric>.json`.

`repeat` asks about every item a second time and counts how many
verdicts stayed the same. The saved verdicts are not replaced.

`memory` judges the memory claims that the writers of one results file
were shown, each against the mail it is taken from, by the same rubric
and as blind. It says how many are supported, and names the ones cited
at a sentence a case needs. It writes `evals/judge/memory-<file>.json`
and leaves the verdicts of record and the owner's sheet as they are.

Exit code 1 when a claim could not be judged or a results file has a
row without a trace.
"""

import argparse
import asyncio
import hashlib
import json
import os
import pathlib
import sys
from typing import Any

from utility_driven_rag_agent import agent_cli
from utility_driven_rag_agent.gathering.application import judging_service
from utility_driven_rag_agent.gathering.domain import arms
from utility_driven_rag_agent.gathering.domain import judging
from utility_driven_rag_agent.gathering.domain import memory_needs
from utility_driven_rag_agent.gathering.domain import traces
from utility_driven_rag_agent.gathering.infrastructure import agents
from utility_driven_rag_agent.gathering.infrastructure import jsonl_mailbox
from utility_driven_rag_agent.gathering.infrastructure import judge_adapters
from utility_driven_rag_agent.runtime import settings

_ROOT = pathlib.Path(__file__).resolve().parents[2]
_OUT = _ROOT / "evals" / "judge"
_VERDICTS = _OUT / f"verdicts-{judging.RUBRIC_VERSION}.json"
_ORIGINS = _OUT / "origins.json"
_SHEET = _OUT / "labels.md"
_AGREEMENT = _OUT / "agreement.json"


def _in_repo(path: str) -> pathlib.Path:
    found = pathlib.Path(path)
    return found if found.is_absolute() else _ROOT / found


def _system_sha256() -> str:
    return hashlib.sha256(judging.system().encode("utf-8")).hexdigest()


def written_of(
    results: list[pathlib.Path],
) -> tuple[list[judging.Written], list[str]]:
    """The briefs of some results files, and the rows that have no trace."""
    written: list[judging.Written] = []
    unread: list[str] = []
    for path in results:
        saved: dict[str, Any] = json.loads(path.read_text("utf-8"))
        for row in saved["results"]:
            trace_path = row.get("trace_path")
            if row["crashed"] or not trace_path:
                unread.append(f"{path.name} {row['case_id']}")
                continue
            trace = traces.Trace.model_validate_json(
                agent_cli.saved_trace(trace_path).read_text("utf-8")
            )
            written.append(
                judging.Written(
                    results=path.name,
                    run_id=trace.run_id,
                    case_id=row["case_id"],
                    arm=str(row.get("arm") or saved.get("agent") or ""),
                    brief=trace.brief,
                )
            )
    return written, unread


def _collected(
    config: settings.Settings, results: list[pathlib.Path]
) -> tuple[judging.Collected, list[str]]:
    mailbox = jsonl_mailbox.JsonlMailbox(agent_cli.in_repo(config.mailbox_path))
    written, unread = written_of(results)
    return judging.collect(written, mailbox.find), unread


def known_verdicts() -> dict[str, judging.Judged]:
    """The verdicts saved under the present rubric, by item id.

    Raises:
        SystemExit: The saved verdicts were given under other words than
            the rubric has now. A changed rubric needs a new version.
    """
    if not _VERDICTS.exists():
        return {}
    saved: dict[str, Any] = json.loads(_VERDICTS.read_text("utf-8"))
    if saved["system_sha256"] != _system_sha256():
        sys.exit(
            f"The rubric's words changed and its version did not "
            f"({judging.RUBRIC_VERSION}). Give it a new version: the "
            f"saved verdicts answer the old words."
        )
    return {
        key: judging.Judged.model_validate(value)
        for key, value in saved["verdicts"].items()
    }


def of_record(
    collected: judging.Collected, judged: dict[str, judging.Judged]
) -> dict[str, judging.Verdict]:
    """The verdicts of record: the judge's, held to the numbers by code."""
    return {
        one.item_id: judging.settled(judged[one.item_id].verdict, one)
        for one in collected.items
        if one.item_id in judged
    }


def _results_judged() -> list[pathlib.Path]:
    if not _ORIGINS.exists():
        sys.exit("Nothing judged yet. Run `make judge RESULTS=...` first.")
    saved: dict[str, Any] = json.loads(_ORIGINS.read_text("utf-8"))
    return [_in_repo(one) for one in saved["results"]]


async def _run(results: list[pathlib.Path]) -> bool:
    config = settings.load()
    collected, unread = _collected(config, results)
    _, write_model, model_name = agents.build_models(
        config.llm_model, config.ollama_base_url
    )
    known = known_verdicts()
    found = await judging_service.judge_items(
        collected.items, judge_adapters.PydanticAIClaimJudge(write_model), known
    )
    verdicts = known | found.verdicts
    _OUT.mkdir(parents=True, exist_ok=True)
    _VERDICTS.write_text(
        json.dumps(
            {
                "rubric_version": judging.RUBRIC_VERSION,
                "system_sha256": _system_sha256(),
                "model": model_name,
                "verdicts": {
                    key: verdicts[key].model_dump(mode="json")
                    for key in sorted(verdicts)
                },
            },
            indent=2,
        )
        + "\n",
        "utf-8",
    )
    by_id = {one.item_id: one for one in collected.items}
    _ORIGINS.write_text(
        json.dumps(
            {
                "note": "Which claim stood where. Not given to the judge "
                "and not shown on the owner's sheet.",
                "results": [str(one.relative_to(_ROOT)) for one in results],
                "items": {
                    key: {
                        "claim": by_id[key].claim,
                        "cites": [one.message_id for one in by_id[key].sources],
                        "numbers_its_mail_does_not_hold": (
                            judging.figures_missing(by_id[key])
                        ),
                        "origins": [
                            one.model_dump(mode="json") for one in stood
                        ],
                    }
                    for key, stood in collected.origins.items()
                },
                "claims_citing_no_stored_mail": [
                    one.model_dump(mode="json") for one in collected.unreadable
                ],
            },
            indent=2,
        )
        + "\n",
        "utf-8",
    )
    said = of_record(collected, found.verdicts)
    held = sum(
        1
        for key, verdict in said.items()
        if verdict is not found.verdicts[key].verdict
    )
    claims = sum(len(stood) for stood in collected.origins.values())
    print(
        f"rubric {judging.RUBRIC_VERSION}, judge {model_name}: "
        f"{claims} claims are {len(collected.items)} different items, "
        f"{len(found.asked)} asked now, {len(known)} known before, "
        f"{len(found.failed)} failed"
    )
    for name, row in judging.tally(collected.origins, said).items():
        print(
            f"{name}: {row['claims']} claims, supported "
            f"{row['supported']}, partly {row['partly']}, unsupported "
            f"{row['unsupported']}, not judged {row['not_judged']}"
        )
    print(
        f"The counts are the verdicts of record: the judge's, with a "
        f"supported claim made partly when it holds a number its mail "
        f"does not. That changed {held} of {len(said)} items."
    )
    for line in unread:
        print(f"no trace to read: {line}")
    for origin in collected.unreadable:
        print(
            f"cites no stored mail: {origin.results} {origin.case_id} "
            f"item {origin.position}"
        )
    print(f"written {_VERDICTS.relative_to(_ROOT)}")
    return not (found.failed or unread)


async def _memory(results: pathlib.Path) -> bool:
    """Judges the memory claims shown to the writers of a results file."""
    config = settings.load()
    stored = agent_cli.stored_mail(config)
    cases = {case.case_id: case for case in agent_cli.load_cases(config)}
    saved: dict[str, Any] = json.loads(results.read_text("utf-8"))
    items: dict[str, judging.Item] = {}
    # Where each item was shown. Kept apart: the judge never sees it.
    stood: dict[str, list[dict[str, Any]]] = {}
    unread: list[str] = []
    for row in saved["results"]:
        trace_path = row.get("trace_path")
        case = cases.get(row["case_id"])
        if row["crashed"] or not trace_path or case is None:
            unread.append(row["case_id"])
            continue
        trace = traces.Trace.model_validate_json(
            agent_cli.saved_trace(trace_path).read_text("utf-8")
        )
        if trace.pipeline is None:
            continue
        needs = [
            *(case.critical_groups or [[one] for one in case.critical_ids]),
            *([one] for one in case.superseded_ids),
        ]
        for claim in arms.delivered_memory(trace.pipeline):
            cited = [
                stored[span.message_id]
                for span in claim.sources
                if span.message_id in stored
            ]
            if not cited:
                unread.append(f"{row['case_id']} {claim.claim_id}")
                continue
            made = judging.item(claim.text, cited)
            items[made.item_id] = made
            stood.setdefault(made.item_id, []).append(
                {
                    "case_id": row["case_id"],
                    "claim_id": claim.claim_id,
                    "at_a_needed_sentence": any(
                        memory_needs.cited_at(claim, ids, case.quotes, stored)
                        for ids in needs
                    ),
                }
            )
    _, write_model, model_name = agents.build_models(
        config.llm_model, config.ollama_base_url
    )
    ordered = [items[key] for key in sorted(items)]
    found = await judging_service.judge_items(
        ordered, judge_adapters.PydanticAIClaimJudge(write_model), {}
    )
    said = {
        one.item_id: judging.settled(found.verdicts[one.item_id].verdict, one)
        for one in ordered
        if one.item_id in found.verdicts
    }
    counts = {
        verdict.value: sum(1 for one in said.values() if one is verdict)
        for verdict in judging.Verdict
    }
    shown = sum(len(places) for places in stood.values())
    print(
        f"rubric {judging.RUBRIC_VERSION}, judge {model_name}: {shown} "
        f"memory claims shown are {len(ordered)} different items, "
        f"{len(found.failed)} failed"
    )
    print(
        f"supported {counts['supported']}, partly {counts['partly']}, "
        f"unsupported {counts['unsupported']}"
    )
    print("the claims cited at a sentence a case needs:")
    for key in sorted(stood):
        for place in stood[key]:
            if place["at_a_needed_sentence"]:
                verdict = said.get(key)
                print(
                    f"  {place['case_id']:<4} {place['claim_id']}  "
                    f"{verdict.value if verdict else 'not judged'}"
                )
    for line in unread:
        print(f"not read: {line}")
    _OUT.mkdir(parents=True, exist_ok=True)
    out = _OUT / f"memory-{results.stem}.json"
    out.write_text(
        json.dumps(
            {
                "note": "Memory claims shown to writers, judged against "
                "the mail they are taken from. Not part of the verdicts "
                "of record or of the owner's sheet.",
                "results": str(results.relative_to(_ROOT)),
                "rubric_version": judging.RUBRIC_VERSION,
                "system_sha256": _system_sha256(),
                "model": model_name,
                "claims_shown": shown,
                "items": len(ordered),
                "counts": counts,
                "not_judged": list(found.failed),
                "verdicts": {
                    key: {
                        "claim": items[key].claim,
                        "cites": [one.message_id for one in items[key].sources],
                        "verdict": said[key].value if key in said else None,
                        "judge_said": (
                            found.verdicts[key].model_dump(mode="json")
                            if key in found.verdicts
                            else None
                        ),
                        "numbers_its_mail_does_not_hold": (
                            judging.figures_missing(items[key])
                        ),
                        "shown_in": stood[key],
                    }
                    for key in sorted(items)
                },
            },
            indent=2,
        )
        + "\n",
        "utf-8",
    )
    print(f"written {out.relative_to(_ROOT)}")
    return not (found.failed or unread)


def _sheet(size: int) -> None:
    config = settings.load()
    collected, _ = _collected(config, _results_judged())
    said = of_record(collected, known_verdicts())
    labels = (
        judging.read_labels(_SHEET.read_text("utf-8"))
        if _SHEET.exists()
        else {}
    )
    by_id = {one.item_id: one for one in collected.items}
    # A sheet the owner has begun keeps its items: a new draw would
    # throw labels away.
    kept = [by_id[key] for key in labels if key in by_id]
    drawn = kept or judging.sample(collected.items, size, said or None)
    _SHEET.write_text(judging.render_sheet(drawn, labels), "utf-8")
    done = sum(
        1
        for one in drawn
        if labels.get(one.item_id, judging.OPEN)
        not in (judging.OPEN, judging.UNCLEAR)
    )
    print(
        f"written {_SHEET.relative_to(_ROOT)}: {len(drawn)} claims, "
        f"{done} labelled"
    )


async def _control(size: int) -> bool:
    config = settings.load()
    collected, _ = _collected(config, _results_judged())
    known = known_verdicts()
    supported = [
        one
        for one in collected.items
        if one.item_id in known
        and known[one.item_id].verdict is judging.Verdict.SUPPORTED
    ]
    made = judging.controls(supported, size)
    _, write_model, model_name = agents.build_models(
        config.llm_model, config.ollama_base_url
    )
    found = await judging_service.judge_items(
        [one.item for one in made],
        judge_adapters.PydanticAIClaimJudge(write_model),
        {},
    )
    rows: list[dict[str, Any]] = []
    for one in made:
        answer = found.verdicts.get(one.item.item_id)
        rows.append(
            {
                "kind": one.kind,
                "made_from": one.of,
                "claim": one.item.claim,
                "against": [cited.message_id for cited in one.item.sources],
                "verdict": answer.verdict.value if answer else None,
                "reason": answer.reason if answer else None,
                "numbers_its_mail_does_not_hold": judging.figures_missing(
                    one.item
                ),
            }
        )
    report: dict[str, Any] = {
        "rubric_version": judging.RUBRIC_VERSION,
        "model": model_name,
        "made_from_supported_items": min(size, len(supported)),
        "kinds": {},
        "controls": rows,
    }
    print(
        f"rubric {judging.RUBRIC_VERSION}, judge {model_name}: claims made "
        f"wrong on purpose from {min(size, len(supported))} supported items"
    )
    for kind in (judging.ANOTHER_MAIL, judging.CHANGED_NUMBER):
        of_kind = [row for row in rows if row["kind"] == kind]
        judged = [row for row in of_kind if row["verdict"]]
        noticed = [row for row in judged if row["verdict"] != "supported"]
        by_code = [
            row for row in judged if row["numbers_its_mail_does_not_hold"]
        ]
        either = [
            row
            for row in judged
            if row["verdict"] != "supported"
            or row["numbers_its_mail_does_not_hold"]
        ]
        report["kinds"][kind] = {
            "made": len(of_kind),
            "judged": len(judged),
            "noticed_by_the_judge": len(noticed),
            "caught_by_the_number_check": len(by_code),
            "not_supported_on_record": len(either),
            "called_unsupported": sum(
                1 for row in judged if row["verdict"] == "unsupported"
            ),
            "called_partly": sum(
                1 for row in judged if row["verdict"] == "partly"
            ),
            "called_supported": len(judged) - len(noticed),
        }
        print(
            f"{kind}: the judge noticed {len(noticed)} of {len(judged)} "
            f"(unsupported {report['kinds'][kind]['called_unsupported']}, "
            f"partly {report['kinds'][kind]['called_partly']}). The "
            f"number check caught {len(by_code)}. Not supported on "
            f"record: {len(either)} of {len(judged)}"
        )
        for row in judged:
            if row not in either:
                print(f"  passed as supported: {row['claim'][:120]}")
    out = _OUT / f"control-{judging.RUBRIC_VERSION}.json"
    out.write_text(json.dumps(report, indent=2) + "\n", "utf-8")
    print(f"written {out.relative_to(_ROOT)}")
    return not found.failed


async def _repeat() -> bool:
    """Asks about every item again and compares with the saved verdicts."""
    config = settings.load()
    collected, _ = _collected(config, _results_judged())
    saved = known_verdicts()
    _, write_model, model_name = agents.build_models(
        config.llm_model, config.ollama_base_url
    )
    again = await judging_service.judge_items(
        collected.items, judge_adapters.PydanticAIClaimJudge(write_model), {}
    )
    both = [
        one
        for one in collected.items
        if one.item_id in saved and one.item_id in again.verdicts
    ]
    changed = [
        {
            "item_id": one.item_id,
            "claim": one.claim,
            "saved": saved[one.item_id].verdict.value,
            "again": again.verdicts[one.item_id].verdict.value,
        }
        for one in both
        if saved[one.item_id].verdict is not again.verdicts[one.item_id].verdict
    ]
    out = _OUT / f"repeat-{judging.RUBRIC_VERSION}.json"
    out.write_text(
        json.dumps(
            {
                "rubric_version": judging.RUBRIC_VERSION,
                "model": model_name,
                "items_asked_again": len(both),
                "same_verdict": len(both) - len(changed),
                "failed": len(again.failed),
                "changed": changed,
            },
            indent=2,
        )
        + "\n",
        "utf-8",
    )
    print(
        f"rubric {judging.RUBRIC_VERSION}, judge {model_name}: asked again "
        f"about {len(both)} items, same verdict for "
        f"{len(both) - len(changed)}, {len(again.failed)} failed"
    )
    for row in changed:
        print(
            f"  {row['item_id']}: {row['saved']} then {row['again']}: "
            f"{row['claim'][:90]}"
        )
    print(f"written {out.relative_to(_ROOT)}")
    return not again.failed


def _agreement() -> None:
    if not _SHEET.exists():
        sys.exit("No sheet yet. Run `make judge-sheet` first.")
    collected, _ = _collected(settings.load(), _results_judged())
    said = of_record(collected, known_verdicts())
    found = judging.agreement(
        judging.read_labels(_SHEET.read_text("utf-8")), said
    )
    _AGREEMENT.write_text(
        json.dumps(found.model_dump(mode="json"), indent=2) + "\n", "utf-8"
    )
    print(
        f"rubric {found.rubric_version}: {found.on_the_sheet} claims on "
        f"the sheet, {found.compared} labelled by the owner and judged, "
        f"{found.open} open, {found.unclear} unclear, "
        f"{found.not_judged} not judged"
    )
    if not found.compared:
        print("No label yet: agreement is not measured.")
        return
    print(
        f"same label: {found.agree} of {found.compared}. Same answer to "
        f"supported or not: {found.agree_supported_or_not} of "
        f"{found.compared}"
    )
    for one in found.disagreements:
        print(
            f"  {one.item_id}: owner {one.owner.value}, judge {one.judge.value}"
        )


def main() -> None:
    """Judges, writes the sheet or counts agreement."""
    os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")
    parser = argparse.ArgumentParser(prog="judge", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run")
    run.add_argument("results", nargs="+", type=pathlib.Path)
    sheet = commands.add_parser("sheet")
    sheet.add_argument("--size", type=int, default=18)
    commands.add_parser("agreement")
    commands.add_parser("repeat")
    control = commands.add_parser("control")
    control.add_argument("--size", type=int, default=20)
    memory = commands.add_parser("memory")
    memory.add_argument("results", type=pathlib.Path)
    arguments = parser.parse_args()
    if arguments.command == "memory":
        results = _in_repo(str(arguments.results))
        sys.exit(0 if asyncio.run(_memory(results)) else 1)
    if arguments.command == "run":
        results = [_in_repo(str(one)) for one in arguments.results]
        sys.exit(0 if asyncio.run(_run(results)) else 1)
    if arguments.command == "repeat":
        sys.exit(0 if asyncio.run(_repeat()) else 1)
    if arguments.command == "control":
        sys.exit(0 if asyncio.run(_control(arguments.size)) else 1)
    if arguments.command == "sheet":
        _sheet(arguments.size)
    else:
        _agreement()


if __name__ == "__main__":
    main()
