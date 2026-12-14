"""Checks that saved runs of several arms can be compared (T07.3, T09.1).

    make arms-check RESULTS="evals/results/<a>.json evals/results/<b>.json"

It reads the results files and their saved traces. No model is asked
and nothing is run again. It checks what must be the same for every
arm, and what each arm must show of its own:

- the same model, search, case set, snapshot, ceilings and memory share,
  the same model versions where the files record them, and for arms C
  to G the same controller prompts,
- one row per case in every file, failures included,
- per run: every search held to one eligibility, the same as the other
  arms' for that case, and every search charged as one lookup,
- per run: evidence, lookups, model requests and tokens inside the
  ceilings, and every token shown to the writer charged as evidence,
- per case: the same memory slice, text and charge in every arm that
  reads memory,
- a run that looked nothing up still has a graded row,
- arms C to G: the plan is recorded before the first search,
- arm D: no advice. Arm E: its numbers are its own plan's. Arm G: its
  numbers are the ones its seed gives for that trigger,
- arm F: each run read the decision model's answer made for exactly
  its input, cutoff, model and repetition, and a run without an answer
  is flagged.

It prints one line per file, then every problem. It writes
`evals/arms/<first file>.json`, or `<first file>-<label>.json` with
`--label`. Exit code 1 when a problem was found.
"""

import argparse
import collections
import json
import pathlib
import sys
from typing import Any

from utility_driven_rag_agent import agent_cli
from utility_driven_rag_agent.gathering.application import controller
from utility_driven_rag_agent.gathering.domain import arms
from utility_driven_rag_agent.gathering.domain import budgets
from utility_driven_rag_agent.gathering.domain import control
from utility_driven_rag_agent.gathering.domain import scoring
from utility_driven_rag_agent.gathering.domain import traces
from utility_driven_rag_agent.gathering.infrastructure import estimator_adapters

_ROOT = pathlib.Path(__file__).resolve().parents[2]
_OUT = _ROOT / "evals" / "arms"
# What every file must agree on, whatever its arm.
_COMMON = ("model", "embed_model", "case_set", "snapshot", "ceilings")
_ASPECTS = {"context", "sources", "conflicts", "gaps", "stop", "trajectory"}


def _in_repo(path: str) -> pathlib.Path:
    found = pathlib.Path(path)
    return found if found.is_absolute() else _ROOT / found


def _shown(path: pathlib.Path) -> str:
    """A path as it is printed: from the repo root when it is inside."""
    return str(path.relative_to(_ROOT) if path.is_relative_to(_ROOT) else path)


def _name(saved: dict[str, Any]) -> str:
    return f"{saved.get('arm')} r{saved.get('repetition', 1)}"


class _Check:
    """Gathers problems, each with the file and case it was found in."""

    def __init__(self) -> None:
        self.problems: list[str] = []
        self.checked = 0

    def that(self, holds: bool, where: str, what: str) -> None:
        self.checked += 1
        if not holds:
            self.problems.append(f"{where}: {what}")


def _run_checks(
    check: _Check, where: str, row: dict[str, Any], trace: traces.Trace
) -> None:
    """What must hold inside one run, whatever its arm."""
    record = trace.pipeline
    if record is None:
        check.that(False, where, "the trace holds no pipeline record")
        return
    usage, ceilings = record.usage, record.ceilings
    held = {one.eligibility for one in record.searches}
    check.that(len(held) <= 1, where, "its searches differ in eligibility")
    lookups = [
        one
        for one in record.charges
        if one.kind is budgets.ChargeKind.RETRIEVAL
    ]
    check.that(
        len(lookups) == len(record.searches) == usage.retrieval_requests,
        where,
        f"{len(record.searches)} searches, {len(lookups)} lookup charges, "
        f"{usage.retrieval_requests} counted",
    )
    check.that(
        usage.retrieval_requests <= ceilings.retrieval_requests,
        where,
        "more lookups than the ceiling",
    )
    check.that(
        usage.evidence_tokens <= ceilings.evidence_tokens,
        where,
        f"{usage.evidence_tokens} evidence tokens, above the ceiling",
    )
    check.that(
        usage.model_requests <= ceilings.model_requests,
        where,
        f"{usage.model_requests} model requests, above the ceiling",
    )
    check.that(
        usage.total_tokens <= ceilings.total_tokens,
        where,
        f"{usage.total_tokens} tokens, above the ceiling",
    )
    # Every token a writer was shown is charged, memory included. A
    # run whose writer never ran is charged what was packed for it.
    read = record.memory.tokens if record.memory is not None else 0
    packed = (
        sum(one.tokens for one in record.packed.mails) if record.packed else 0
    )
    check.that(
        usage.evidence_tokens == packed + read,
        where,
        f"{usage.evidence_tokens} evidence tokens charged, "
        f"{packed} of mail and {read} of memory packed",
    )
    check.that(usage.memory_tokens == read, where, "memory charged wrongly")
    if not record.searches:
        graded = set(row.get("aspects") or {}) == _ASPECTS
        check.that(graded, where, "a run with no lookup has no graded row")


def _controller_checks(
    check: _Check,
    where: str,
    row: dict[str, Any],
    trace: traces.Trace,
    numbers: scoring.ScoringConfig,
) -> None:
    """What an arm with a controller must show of its own."""
    record = trace.pipeline
    if record is None or record.controller is None:
        check.that(False, where, "no controller record")
        return
    steering = record.controller
    names = [(one.kind, one.name) for one in trace.steps]
    plans = [
        index
        for index, (_, name) in enumerate(names)
        if name == controller.PLAN
    ]
    tools = [
        index
        for index, (kind, _) in enumerate(names)
        if kind is traces.StepKind.TOOL
    ]
    if steering.plan is not None:
        check.that(
            bool(plans) and (not tools or plans[0] < tools[0]),
            where,
            "the plan is not recorded before the first search",
        )
        check.that(
            steering.plan_sha256 == control.fingerprint(steering.plan),
            where,
            "the plan's fingerprint is not the plan's",
        )
    arm = record.arm
    estimate = steering.estimate
    advised = [turn for turn in steering.turns if turn.advice is not None]
    if not arms.advised(arm):
        check.that(estimate is None, where, "an estimate in an arm without")
        check.that(not advised, where, "advice shown in an arm without")
        return
    if arm is arms.Arm.E and steering.plan is not None:
        own = {
            kind: numbers.level_likelihood[level]
            for kind, level in steering.plan.levels().items()
        }
        check.that(
            estimate is not None
            and estimate.source is control.Source.PLAN
            and dict(estimate.likelihood) == own,
            where,
            "arm E's numbers are not its own plan's",
        )
    if arm is arms.Arm.G:
        seed = row.get("advice_seed")
        drawn = (
            {
                kind: numbers.level_likelihood[level]
                for kind, level in control.random_levels(
                    seed, trace.trigger_id or trace.trigger
                ).items()
            }
            if isinstance(seed, int)
            else None
        )
        check.that(
            estimate is not None
            and estimate.source is control.Source.RANDOM
            and dict(estimate.likelihood) == drawn,
            where,
            "arm G's numbers are not the ones its seed gives",
        )
    if estimate is None:
        check.that(
            steering.degraded,
            where,
            "no numbers for the advice, and the run is not flagged",
        )
        check.that(not advised, where, "advice shown without numbers")


def _batch_checks(
    check: _Check,
    name: str,
    saved: dict[str, Any],
    loaded: dict[str, traces.Trace],
) -> dict[str, Any] | None:
    """Arm F: each run read the answer made for exactly its request."""
    told = saved.get("decision_model") or {}
    path = told.get("batch")
    if not path:
        check.that(False, name, "arm F names no batch of the decision model")
        return None
    batch = estimator_adapters.Batch.model_validate_json(
        _in_repo(path).read_text("utf-8")
    )
    per_case = estimator_adapters.entries_by_case(batch)
    check.that(
        batch.repetition == saved.get("repetition", 1),
        name,
        "the batch is of another repetition",
    )
    check.that(
        not told.get("not_used"),
        name,
        f"the batch was not the runs' own: {told.get('not_used')}",
    )
    used = answered = 0
    for case_id, trace in loaded.items():
        where = f"{name} {case_id}"
        entries = per_case.get(case_id, ())
        check.that(len(entries) == 1, where, f"{len(entries)} batch entries")
        record = trace.pipeline
        if len(entries) != 1 or record is None or record.controller is None:
            continue
        entry = entries[0]
        step = next(
            (one for one in trace.steps if one.name == controller.ESTIMATE),
            None,
        )
        estimate = record.controller.estimate
        if entry.requests == 0:
            # Never sent: the run refuses it by the same rule.
            check.that(estimate is None, where, "numbers without a request")
            continue
        if step is None:
            check.that(False, where, "no step of the decision model")
            continue
        check.that(
            step.arguments.get("binding") == entry.binding
            and step.arguments.get("input_sha256") == entry.input_sha256,
            where,
            "the run's request is not the one the answer was made for",
        )
        check.that(
            step.arguments.get("batched") is True,
            where,
            "a batched answer is not marked as batched",
        )
        check.that(
            step.arguments.get("model_digest") == batch.model_digest
            and step.arguments.get("repetition") == batch.repetition,
            where,
            "the answer is of another model version or repetition",
        )
        check.that(
            record.memory is None
            or entry.memory_digest == record.memory.slice.digest,
            where,
            "the answer was made for another memory slice",
        )
        check.that(entry.as_of == trace.run.as_of, where, "another cutoff")
        used += 1
        if entry.likelihood is None or estimator_adapters.problem(
            entry.likelihood
        ):
            # No answer, or one that is not five probabilities.
            check.that(
                estimate is None and record.controller.degraded,
                where,
                "a request without a usable answer is not flagged in its run",
            )
            continue
        answered += 1
        check.that(
            estimate is not None
            and estimate.source is control.Source.DECISION_MODEL
            and dict(estimate.likelihood) == dict(entry.likelihood)
            and estimate.input_sha256 == entry.input_sha256,
            where,
            "the run's numbers are not the batch's answer",
        )
        charge = next(
            (one for one in record.charges if one.step_id == "estimate-1"),
            None,
        )
        check.that(
            charge is not None
            and (charge.requests, charge.input_tokens, charge.seconds)
            == (entry.requests, entry.input_tokens, entry.seconds),
            where,
            "the run is not charged its own request of the batch",
        )
    return {
        "batch": path,
        "model": batch.model,
        "model_digest": batch.model_digest,
        "repetition": batch.repetition,
        "entries": len(batch.entries),
        "runs_bound_to_their_entry": used,
        "runs_with_an_answer": answered,
        "startup_seconds": batch.startup_seconds,
        "wall_seconds": batch.wall_seconds,
        "request_seconds": round(sum(one.seconds for one in batch.entries), 3),
    }


def main() -> None:
    """Checks the files and prints what it found."""
    parser = argparse.ArgumentParser(prog="arms-check", description=__doc__)
    parser.add_argument("results", nargs="+")
    parser.add_argument(
        "--label",
        help="Added to the report's file name, to keep an earlier report.",
    )
    parser.add_argument(
        "--no-save",
        action="store_true",
        help="print only, write no report under evals/arms",
    )
    arguments = parser.parse_args()
    paths = [_in_repo(one) for one in arguments.results]
    files = [json.loads(path.read_text("utf-8")) for path in paths]
    check = _Check()
    numbers = scoring.ScoringConfig()

    first = files[0]
    for saved in files[1:]:
        for key in _COMMON:
            check.that(
                saved.get(key) == first.get(key),
                _name(saved),
                f"{key} differs from {_name(first)}",
            )
    # Results made before the versions were recorded do not hold them.
    versioned = [one for one in files if one.get("model_versions")]
    for saved in versioned[1:]:
        check.that(
            saved["model_versions"] == versioned[0]["model_versions"],
            _name(saved),
            f"the model versions differ from {_name(versioned[0])}",
        )
    reading = [one for one in files if one.get("memory_snapshot")]
    for saved in reading[1:]:
        for key in ("memory_snapshot", "memory_tokens"):
            check.that(
                saved.get(key) == reading[0].get(key),
                _name(saved),
                f"{key} differs from {_name(reading[0])}",
            )
    steered = [one for one in files if one.get("controller")]
    for saved in steered[1:]:
        for key in ("plan_system_sha256", "decide_system_sha256"):
            check.that(
                saved["controller"][key] == steered[0]["controller"][key],
                _name(saved),
                f"the controller's {key} differs from {_name(steered[0])}",
            )

    cases = [row["case_id"] for row in first["results"]]
    # Per case: what each file's run was held to, and the memory it read.
    held: dict[str, dict[str, Any]] = collections.defaultdict(dict)
    read: dict[str, dict[str, Any]] = collections.defaultdict(dict)
    lines: list[dict[str, Any]] = []
    batches: list[dict[str, Any]] = []
    for path, saved in zip(paths, files, strict=True):
        name = _name(saved)
        rows = saved["results"]
        ids = [row["case_id"] for row in rows]
        check.that(
            sorted(ids) == sorted(cases) and len(set(ids)) == len(ids),
            name,
            "not one row per case of the first file",
        )
        arm = arms.Arm(saved["arm"])
        # A control or a change under test is not the arm as compared.
        check.that(
            not saved.get("control"),
            name,
            f"a control, its search weakened: {saved.get('control')}",
        )
        check.that(
            not saved.get("change"),
            name,
            f"a run with a change under test: {saved.get('change')}",
        )
        loaded: dict[str, traces.Trace] = {}
        for row in rows:
            where = f"{name} {row['case_id']}"
            if row.get("crashed") or not row.get("trace_path"):
                check.that(False, where, "the run crashed: no trace")
                continue
            trace = traces.Trace.model_validate_json(
                agent_cli.saved_trace(row["trace_path"]).read_text("utf-8")
            )
            loaded[row["case_id"]] = trace
            _run_checks(check, where, row, trace)
            record = trace.pipeline
            if record is None:
                continue
            check.that(record.arm is arm, where, "the trace is of another arm")
            if record.searches:
                held[row["case_id"]][name] = record.searches[0].eligibility
            if arms.reads_memory(arm):
                shown = record.memory
                read[row["case_id"]][name] = (
                    (shown.slice.digest, shown.tokens, shown.block)
                    if shown is not None
                    else None
                )
            else:
                check.that(record.memory is None, where, "arm A read memory")
            if arms.has_controller(arm):
                _controller_checks(check, where, row, trace, numbers)
        if arm is arms.Arm.F:
            told = _batch_checks(check, name, saved, loaded)
            if told is not None:
                batches.append(told)
        grades = (saved.get("separate_grades") or {}).get("needs", {})
        count = max(len(rows), 1)
        lines.append(
            {
                "file": _shown(path),
                "arm": saved["arm"],
                "repetition": saved.get("repetition", 1),
                "cases": len(rows),
                "passed": saved["passed"],
                "needs": grades.get("needs"),
                "reached_the_writer": grades.get("reached_the_writer"),
                "used": grades.get("used"),
                "lost_at_control": grades.get("lost_at_control"),
                "lost_at_retrieval": grades.get("lost_at_retrieval"),
                "lost_at_packing": grades.get("lost_at_packing"),
                "lost_at_writing": grades.get("lost_at_writing"),
                "lookups_per_run": round(
                    sum(row.get("searches_tried", 0) for row in rows) / count, 2
                ),
                "runs_without_a_lookup": sum(
                    1 for row in rows if row.get("searches_tried") == 0
                ),
                "model_calls_per_run": round(
                    sum(row.get("model_calls", 0) for row in rows) / count, 2
                ),
                "seconds_per_run": round(
                    sum(row.get("seconds", 0.0) for row in rows) / count, 1
                ),
                "degraded_runs": saved.get("degraded_runs", 0),
                "writer_not_called": sum(
                    1 for row in rows if not row.get("writer_called", True)
                ),
            }
        )

    for case_id in cases:
        kinds = set(held[case_id].values())
        check.that(
            len(kinds) <= 1,
            case_id,
            "the arms were not held to the same mail and cutoff: "
            + ", ".join(sorted(held[case_id])),
        )
        slices = {repr(one) for one in read[case_id].values()}
        check.that(
            len(slices) <= 1,
            case_id,
            "the arms that read memory did not read the same slice",
        )

    print(
        f"{'arm':4}{'rep':>4}{'passed':>8}{'reached':>9}{'used':>6}"
        f"{'ctl':>5}{'ret':>5}{'pack':>6}{'wri':>5}{'lookups':>9}"
        f"{'calls':>7}{'s/run':>7}{'degr':>6}"
    )
    for one in lines:
        print(
            f"{one['arm']:4}{one['repetition']:>4}"
            f"{one['passed']:>5}/{one['cases']:<2}"
            f"{one['reached_the_writer']!s:>6}/{one['needs']!s:<2}"
            f"{one['used']!s:>6}{one['lost_at_control']!s:>5}"
            f"{one['lost_at_retrieval']!s:>5}{one['lost_at_packing']!s:>6}"
            f"{one['lost_at_writing']!s:>5}{one['lookups_per_run']:>9}"
            f"{one['model_calls_per_run']:>7}{one['seconds_per_run']:>7}"
            f"{one['degraded_runs']:>6}"
        )
    for told in batches:
        print(
            f"decision model batch {told['batch']}: {told['entries']} "
            f"entries, {told['runs_bound_to_their_entry']} runs bound to "
            f"theirs, {told['runs_with_an_answer']} with an answer. "
            f"Startup {told['startup_seconds']} s, requests "
            f"{told['request_seconds']} s, wall {told['wall_seconds']} s "
            "(batch times, not a user's waiting time)."
        )
    print()
    for problem in check.problems:
        print(f"PROBLEM  {problem}")
    print(
        f"{check.checked} checks on {len(files)} files, "
        f"{len(check.problems)} problems."
    )
    verdict = "PROBLEMS" if check.problems else "OK"
    if arguments.no_save:
        print(verdict)
    else:
        _OUT.mkdir(parents=True, exist_ok=True)
        suffix = f"-{arguments.label}" if arguments.label else ""
        out = _OUT / f"{paths[0].stem}{suffix}.json"
        out.write_text(
            json.dumps(
                {
                    "files": lines,
                    "decision_batches": batches,
                    "checks": check.checked,
                    "problems": check.problems,
                },
                indent=2,
            )
            + "\n",
            "utf-8",
        )
        print(f"{verdict}  {_shown(out)}")
    sys.exit(1 if check.problems else 0)


if __name__ == "__main__":
    main()
