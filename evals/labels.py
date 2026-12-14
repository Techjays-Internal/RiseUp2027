"""Hand labels for the LLM judge, and how often the judge agrees with them.

python -m evals.labels export evals/results/eval-...-baseline.json
    writes evals/labels/judge-labels.yaml: one answer per case, `human:` left blank.
    The judge's own verdict is not in the file, so it cannot anchor the labeller.
python -m evals.labels agree
    re-judges every labelled answer with the current rubric and reports agreement.
"""

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import yaml
from dotenv import load_dotenv

from evals.judge import CRITERIA, evidence, judge_answer
from pepsight.llm import make_client
from pepsight.tracing.trace import Trace

LABELS_PATH = Path(__file__).resolve().parent / "labels" / "judge-labels.yaml"
DEFAULT_COUNT = 20

HEADER = """\
# Hand labels for the LLM judge (evals/judge.py). For each answer, set `human` to
# pass or fail using the same four criteria the judge uses:
#   answers_question       the first line answers what was asked (all numbers asked for)
#   method_matches         the "how it was computed" line matches the SQL actually run
#   assumptions_stated     any real ambiguity in the question is resolved out loud
#   no_unsupported_claims  nothing stated that the query results do not support
# Do NOT judge whether the number is right; code checks that against reference SQL.
# `human: fail` if any criterion fails. `note` is optional. `queries_run` is what the
# judge sees too (last queries, results cut at 1,500 characters).
"""


class _LabelDumper(yaml.SafeDumper):
    pass


def _block_strings(dumper: yaml.SafeDumper, value: str) -> yaml.ScalarNode:
    style = "|" if "\n" in value else None
    text = "\n".join(line.rstrip() for line in value.splitlines()) if style else value
    return dumper.represent_scalar("tag:yaml.org,2002:str", text, style=style)


_LabelDumper.add_representer(str, _block_strings)


def pick_rows(rows: list[dict[str, Any]], count: int) -> list[dict[str, Any]]:
    first_run = [row for row in rows if row.get("run", 1) == 1]
    failed = [r for r in first_run if r["dimensions"].get("quality", {}).get("passed") is False]
    passed = [r for r in first_run if r["dimensions"].get("quality", {}).get("passed")]
    picked = failed[: count // 2]
    picked += passed[: count - len(picked)]
    return sorted(picked, key=lambda row: row["id"])


def export(results_path: Path, count: int, out: Path) -> None:
    rows = json.loads(results_path.read_text())["cases"]
    entries = [
        {
            "id": row["id"],
            "question": question_of(row),
            "answer": row["answer"],
            "queries_run": evidence(Trace.load(Path(row["trace"]))),
            "trace": row["trace"],
            "earlier_traces": earlier_paths(row),
            "human": "",
            "note": "",
        }
        for row in pick_rows(rows, count)
    ]
    out.parent.mkdir(parents=True, exist_ok=True)
    body = yaml.dump(
        entries, Dumper=_LabelDumper, sort_keys=False, allow_unicode=True, width=10_000
    )
    out.write_text(HEADER + "\n" + body)
    print(f"Wrote {len(entries)} answers to label: {out}")


def earlier_paths(row: dict[str, Any]) -> list[str]:
    from evals.rescore import earlier_trace_paths

    trace = Trace.load(Path(row["trace"]))
    return [str(p) for p in earlier_trace_paths(row, trace, {"setup": True})]


def question_of(row: dict[str, Any]) -> str:
    return json.loads(Path(row["trace"]).read_text())["question"]


def cohen_kappa(pairs: list[tuple[bool, bool]]) -> float:
    n = len(pairs)
    observed = sum(a == b for a, b in pairs) / n
    human_yes = sum(a for a, _ in pairs) / n
    judge_yes = sum(b for _, b in pairs) / n
    expected = human_yes * judge_yes + (1 - human_yes) * (1 - judge_yes)
    return 1.0 if expected == 1 else (observed - expected) / (1 - expected)


def agreement(labels_path: Path) -> int:
    entries = yaml.safe_load(labels_path.read_text())
    labelled = [e for e in entries if str(e.get("human", "")).lower() in ("pass", "fail")]
    if not labelled:
        print(f"No labels yet. Set `human: pass` or `human: fail` in {labels_path}.")
        return 1
    client = make_client()
    pairs = []
    print(f"{'case':<34} {'human':<6} {'judge':<6} judge reason")
    for entry in labelled:
        trace = Trace.load(entry["trace"])
        earlier = tuple(Trace.load(Path(p)) for p in entry.get("earlier_traces") or [])
        verdict = judge_answer(client, entry["question"], entry["answer"], trace, earlier)
        if verdict.passed is None:
            print(f"{entry['id']:<34} judge error: {verdict.reason}")
            continue
        human = entry["human"].lower() == "pass"
        pairs.append((human, verdict.passed))
        mark = "" if human == verdict.passed else "  <-- disagree"
        failed = [c for c in CRITERIA if not verdict.criteria.get(c, True)]
        print(
            f"{entry['id']:<34} {entry['human']:<6} {'pass' if verdict.passed else 'fail':<6} "
            f"{', '.join(failed) or '-'}{mark}"
        )
    agreed = sum(a == b for a, b in pairs)
    print(
        f"\nAgreement: {agreed}/{len(pairs)} ({100 * agreed / len(pairs):.0f}%), "
        f"Cohen's kappa {cohen_kappa(pairs):.2f}"
    )
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Hand labels for the LLM judge.")
    sub = parser.add_subparsers(dest="command", required=True)
    exporter = sub.add_parser("export")
    exporter.add_argument("results", type=Path)
    exporter.add_argument("--count", type=int, default=DEFAULT_COUNT)
    exporter.add_argument("--out", type=Path, default=LABELS_PATH)
    agree = sub.add_parser("agree")
    agree.add_argument("--labels", type=Path, default=LABELS_PATH)
    args = parser.parse_args()
    load_dotenv()
    if args.command == "export":
        export(args.results, args.count, args.out)
        return 0
    return agreement(args.labels)


if __name__ == "__main__":
    sys.exit(main())
