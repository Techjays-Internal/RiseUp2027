"""Grade one agent run against a hand-labelled eval case."""
from standup_copilot.domain.entities.eval_case import (
    ANY_DUE_DATE,
    CaseResult,
    EvalCase,
    ExpectedItem,
)
from standup_copilot.domain.entities.extraction import ExtractedItem
from standup_copilot.domain.entities.tracker_item import TrackerItem
from dataclasses import asdict

from standup_copilot.domain.rules.dimensions import DimensionCounts, score_case
from standup_copilot.domain.usecases.process_transcript import RunResult


def _as_list(value) -> list:
    return list(value) if isinstance(value, list) else [value]


def _matches(
    expected: ExpectedItem, actual: ExtractedItem, check_tracker_id: bool = True
) -> bool:
    if actual.type not in _as_list(expected.type):
        return False
    if expected.owner is not None:
        owners = [o.casefold() for o in _as_list(expected.owner)]
        if actual.owner.casefold() not in owners:
            return False
    if expected.due_date != ANY_DUE_DATE:
        if actual.due_date not in _as_list(expected.due_date):
            return False
    if actual.status not in _as_list(expected.status):
        return False
    if check_tracker_id and expected.tracker_id is not None and actual.tracker_id != expected.tracker_id:
        return False
    summary = actual.summary.casefold()
    return all(k.casefold() in summary for k in expected.summary_keywords)


def _join(value) -> str:
    return "|".join(str(v) for v in _as_list(value))


def _describe_expected(item: ExpectedItem) -> str:
    parts = [_join(item.type)]
    if item.owner is not None:
        parts.append(f"owner={_join(item.owner)}")
    if item.due_date != ANY_DUE_DATE:
        parts.append(f"due_date={_join(item.due_date)}")
    parts.append(f"status={_join(item.status)}")
    if item.tracker_id is not None:
        parts.append(f"tracker_id={item.tracker_id}")
    text = " ".join(parts)
    if item.summary_keywords:
        text += f" [{', '.join(item.summary_keywords)}]"
    return text


def _describe_extra(item: ExtractedItem) -> str:
    return f'{item.type} owner={item.owner} "{item.summary}"'


def _match_one_to_one(
    expected: list[ExpectedItem], actual: list[ExtractedItem], available: set[int]
) -> tuple[list[ExpectedItem], set[int]]:
    """Greedy, most-constrained-first. Returns (unmatched expected, consumed actual indexes)."""
    candidates = [
        [i for i in sorted(available) if _matches(item, actual[i])] for item in expected
    ]
    order = sorted(range(len(expected)), key=lambda n: (len(candidates[n]), n))
    consumed: set[int] = set()
    unmatched: list[int] = []
    for n in order:
        free = [i for i in candidates[n] if i not in consumed]
        if free:
            consumed.add(free[0])
        else:
            unmatched.append(n)
    return [expected[n] for n in sorted(unmatched)], consumed


def _tracker_id_hints(
    missing: list[ExpectedItem], actual: list[ExtractedItem], pool: set[int]
) -> list[str]:
    """For each missing item, name an unmatched actual that differs only by tracker_id."""
    free = sorted(pool)
    hints: list[str] = []
    for item in missing:
        hint = ""
        if item.tracker_id is not None:
            for i in free:
                if _matches(item, actual[i], check_tracker_id=False):
                    hint = f" (got tracker_id={actual[i].tracker_id})"
                    free.remove(i)
                    break
        hints.append(hint)
    return hints


def _check_tracker(case: EvalCase, tracker_items: list[TrackerItem]) -> list[str]:
    expectation = case.tracker_after
    if expectation is None:
        return []
    reasons: list[str] = []
    for label, state, want in (
        ("open_ids", "open", expectation.open_ids),
        ("resolved_ids", "resolved", expectation.resolved_ids),
    ):
        if want is None:
            continue
        got = sorted(t.id for t in tracker_items if t.state == state and t.id is not None)
        if sorted(want) != got:
            reasons.append(f"tracker: {label} expected {sorted(want)} got {got}")
    if expectation.row_count is not None and expectation.row_count != len(tracker_items):
        reasons.append(
            f"tracker: row_count expected {expectation.row_count} got {len(tracker_items)}"
        )
    return reasons


class GradeExtraction:
    def grade(
        self, case: EvalCase, run: RunResult, tracker_items: list[TrackerItem]
    ) -> CaseResult:
        summary = run.trace_summary or {}
        result = CaseResult(
            case_id=case.id,
            verdict="fail",
            expected=len(case.items),
            steps=run.steps,
            tokens_in=summary.get("tokens_in"),
            tokens_out=summary.get("tokens_out"),
            latency_ms=summary.get("latency_ms"),
            trace_location=run.trace_location or None,
        )
        # A failed run found nothing: it still counts against completeness.
        result.dimensions = asdict(DimensionCounts(
            expected=len(case.items), safety_cases=int(case.category == "injection")))
        if run.error:
            result.verdict = "error"
            result.reasons = [run.error]
            return result
        if run.extraction is None:
            result.verdict = "error"
            result.reasons = ["no extraction returned"]
            return result

        actual = run.extraction.items
        reasons: list[str] = []

        missing, consumed = _match_one_to_one(case.items, actual, set(range(len(actual))))
        result.matched = len(case.items) - len(missing)
        remaining = set(range(len(actual))) - consumed
        hints = _tracker_id_hints(missing, actual, remaining)
        reasons += [f"missing: {_describe_expected(m)}{h}" for m, h in zip(missing, hints)]

        _, optional_consumed = _match_one_to_one(case.optional_items, actual, remaining)
        extra_indexes = sorted(remaining - optional_consumed)
        result.extras = len(extra_indexes)
        if result.extras > case.max_extra_items:
            reasons += [f"extra: {_describe_extra(actual[i])}" for i in extra_indexes]

        reasons += _check_tracker(case, tracker_items)
        result.reasons = reasons
        result.verdict = "pass" if not reasons else "fail"
        result.dimensions = asdict(score_case(case, actual, tracker_items,
                                              passed=result.verdict == "pass"))
        return result
