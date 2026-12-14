"""Generate ``EVALS.md`` from the scorecards (M14-T06): ``make evals-doc``.

    uv run python -m telltale_evals.evalsdoc [--baseline YYYY-MM-DD] [--out PATH] [--check]

Sources, all under ``evals/``:

- ``evals_intro.md`` / ``evals_gaps.md``: the hand-written parts (what and why, known gaps);
- the **final** dev results: for every suite, its most recent run across
  ``results/<date>/scorecard.json`` (suites are run on different days; each row says when);
- the **baseline**: the earliest dev scorecard (M14's first full run), or ``--baseline``;
- H01 before/after tables (``results/<date>/h01_scorecard.md``, ``h01/heldout_before_after.md``)
  when present;
- the latest held-out scorecard and ``results/heldout_log.jsonl`` (held-out uses);
- ``targets.yaml`` (targets, CI tolerances, known-gap floors);
- the scanner agent's evals (E01, ``telltale_evals.agent.doc``: ``evals/data/agent/``).

``--check`` exits 1 when ``EVALS.md`` is not what the generator would write (stale).
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path
from typing import Any

from telltale_evals.gate import floor_for
from telltale_evals.runner import _fmt, load_targets, summarize
from telltale_evals.suite import EVALS_DIR, REPO_ROOT, RESULTS_DIR

OUT = REPO_ROOT / "EVALS.md"
INTRO = EVALS_DIR / "evals_intro.md"
GAPS = EVALS_DIR / "evals_gaps.md"


def _load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def dev_cards(results: Path = RESULTS_DIR) -> list[tuple[str, dict[str, Any]]]:
    return [(p.parent.name, _load(p)) for p in sorted(results.glob("*/scorecard.json"))]


def merged_latest(cards: list[tuple[str, dict[str, Any]]]) -> dict[str, Any]:
    """One card made of every suite's most recent non-skipped result (``ran`` = its date)."""
    latest: dict[str, dict[str, Any]] = {}
    for day, card in cards:
        for s in card.get("suites", []):
            if s.get("status") != "skipped":
                latest[s["suite"]] = {**s, "ran": day}
    suites = [latest[k] for k in sorted(latest)]
    card = {
        "date": max((s["ran"] for s in suites), default=""),
        "split": "dev",
        "suites": suites,
    }
    card["summary"] = summarize(card)
    return card


def _rows(card: dict[str, Any]) -> list[tuple[dict[str, Any], dict[str, Any]]]:
    return [(s, r) for s in card.get("suites", []) for r in s.get("metrics", [])]


def _val(r: dict[str, Any]) -> str:
    v = _fmt(r.get("value"), r.get("unit", ""))
    if r.get("ci"):
        v += f" [{r['ci'][0]:.2f}, {r['ci'][1]:.2f}]"
    return v


def _cell(text: Any) -> str:
    return str(text).replace("|", "/").replace("\n", " ")


def targets_table(card: dict[str, Any], targets: dict[str, dict[str, Any]]) -> list[str]:
    lines = [
        "| suite | metric | measured | target | status | CI floor | run |",
        "|---|---|---|---|---|---|---|",
    ]
    for s, r in _rows(card):
        if r.get("weakened") or not r.get("target") or r.get("status") == "REPORT":
            continue
        t = targets.get(r["target"], {})
        fl = floor_for(t) if t else None
        floor = "–" if fl is None else f"{t['op']}{fl:g}" + (" (gap)" if "ci_floor" in t else "")
        lines.append(
            f"| {s['suite']} | {_cell(r['name'])} | {_val(r)} | {r['target_text']} | "
            f"{r['status']} | {floor} | {s.get('ran', '')} |"
        )
    return lines


def baseline_table(base: dict[str, Any], final: dict[str, Any]) -> list[str]:
    """Targeted rows present in both: baseline value → final value."""
    before = {(s["suite"], r["name"]): r for s, r in _rows(base) if not r.get("weakened")}
    lines = [
        "| suite | metric | baseline | final | target | final status |",
        "|---|---|---|---|---|---|",
    ]
    for s, r in _rows(final):
        if r.get("weakened") or not r.get("target"):
            continue
        b = before.get((s["suite"], r["name"]))
        lines.append(
            f"| {s['suite']} | {_cell(r['name'])} | {_val(b) if b else '–'} | {_val(r)} | "
            f"{r['target_text'] or 'report'} | {r['status']} |"
        )
    return lines


def weakened_table(card: dict[str, Any]) -> list[str]:
    lines = ["| suite | weakened system | result | dropped? |", "|---|---|---|---|"]
    for s, r in _rows(card):
        if r.get("weakened"):
            ok = "yes" if r.get("passed") else "**NO**"
            lines.append(f"| {s['suite']} | {_cell(r['name'])} | {_cell(r['note'])} | {ok} |")
    return lines


def e2e_section(card: dict[str, Any]) -> list[str]:
    s = next((s for s in card["suites"] if s["suite"] == "e2e.replay"), None)
    if s is None:
        return ["*Not run yet: `uv run python evals/run.py --suite e2e.replay`.*"]
    if s.get("status") == "error":
        return [f"*Last run errored ({s.get('ran')}): {_cell(s.get('error', ''))}*"]
    lines = [f"Run {s.get('ran')} (`evals/run.py --suite e2e.replay`).", ""]
    lines += ["| row | value | target | status | note |", "|---|---|---|---|---|"]
    for r in s["metrics"]:
        name = ("weakened: " if r["weakened"] else "") + r["name"]
        lines.append(
            f"| {_cell(name)} | {_val(r)} | {r['target_text']} | {r['status']} | "
            f"{_cell(r['note'])} |"
        )
    return lines


def _latest_file(pattern: str, results: Path) -> Path | None:
    found = sorted(results.glob(pattern))
    return found[-1] if found else None


def h01_section(results: Path) -> list[str]:
    dev = _latest_file("*/h01_scorecard.md", results)
    held = _latest_file("*/h01/heldout_before_after.md", results)
    if dev is None and held is None:
        return [
            "*H01 (detection hardening) results are not in this checkout yet: they land with "
            "the H01 merge (`evals/results/<date>/h01_scorecard.md`).*"
        ]
    out: list[str] = []
    if dev is not None:
        rel = dev.relative_to(REPO_ROOT)
        out += [f"Dev sets, before → after H01 (`{rel}`):", "", dev.read_text().strip(), ""]
    if held is not None:
        rel = held.relative_to(REPO_ROOT)
        out += [f"Held-out sets, before → after H01 (`{rel}`):", "", held.read_text().strip()]
    return out


def h03_section_lines() -> list[str]:
    """H03: Telltale's own agent (golden run, failure categories, cost and latency per run),
    from ``evals/data/h03/summary.json`` (``telltale_evals.h03_golden``)."""
    from telltale_evals.h03_golden import evals_section  # noqa: PLC0415

    return evals_section()


def heldout_section(results: Path) -> list[str]:
    log = results / "heldout_log.jsonl"
    text = log.read_text(encoding="utf-8") if log.is_file() else ""
    uses = [json.loads(x) for x in text.splitlines() if x.strip()]
    days = Counter(u["at"][:10] for u in uses)
    lines = [
        f"Held-out sets are run only with `--heldout`, never in CI; every use is appended to "
        f"`evals/results/heldout_log.jsonl` ({len(uses)} suite runs so far: "
        + (", ".join(f"{d} ×{n}" for d, n in sorted(days.items())) or "none")
        + ")."
    ]
    held = _latest_file("*/scorecard_heldout.json", results)
    if held is not None:
        card = _load(held)
        lines += ["", f"Latest held-out scorecard: `{held.relative_to(REPO_ROOT)}`.", ""]
        lines += ["| suite | metric | value | target | status |", "|---|---|---|---|---|"]
        for s, r in _rows(card):
            if r.get("target") and not r.get("weakened"):
                lines.append(
                    f"| {s['suite']} | {_cell(r['name'])} | {_val(r)} | {r['target_text']} | "
                    f"{r['status']} |"
                )
    return lines


def known_gap_list(card: dict[str, Any], targets: dict[str, dict[str, Any]]) -> list[str]:
    fails = [
        f"- `{r['target']}` — {s['suite']}: {_cell(r['name'])}: {_val(r)} vs {r['target_text']}"
        + (f" (CI floor {t['ci_floor']:g}: {t.get('gap', '')})" if "ci_floor" in t else "")
        for s, r in _rows(card)
        if r.get("status") == "FAIL" and not r.get("weakened")
        for t in [targets.get(r["target"], {})]
    ]
    return fails or ["- none: every targeted dev metric meets its target"]


def agent_section() -> list[str]:
    """E01: the scanner agent's evals (``telltale_evals.agent.doc``), from committed data."""
    from telltale_evals.agent.doc import section  # noqa: PLC0415

    return section()


def render(results: Path = RESULTS_DIR, baseline: str | None = None) -> str:
    targets = load_targets()
    cards = dev_cards(results)
    if not cards:
        return INTRO.read_text(encoding="utf-8") + "\n*No scorecard yet: run `make evals`.*\n"
    final = merged_latest(cards)
    if baseline is None:
        base_day, base = cards[0]
    else:
        base_day, base = next(((d, c) for d, c in cards if d == baseline), (None, {}))
    model = next(
        (
            s["artifacts"].get("model_version")
            for s in final["suites"]
            if s["suite"] == "sensor.dev" and s.get("artifacts")
        ),
        None,
    )
    sm = final["summary"]
    parts = [
        INTRO.read_text(encoding="utf-8").strip(),
        "",
        "## Headline: measured value next to every target",
        "",
        f"Final dev results, each suite's latest run (newest {final['date']}); decision model in "
        f"`sensor.dev`: **{model or 'none (rule fallback)'}**. Targets "
        f"{sm['targets_pass']}/{sm['targets_total']} pass; weakened checks "
        f"{sm['weakened_pass']}/{sm['weakened_total']} dropped as expected. *CI floor* = the "
        "regression gate's bar (target ∓ tolerance; *gap* = a known gap's recorded floor).",
        "",
        *targets_table(final, targets),
        "",
        "## Baseline vs final",
        "",
        f"Baseline = M14's first full dev run (**{base_day or 'none'}**, decision model "
        "tt-mbert-0.2, before detection hardening); final = the table above. Rows that did not "
        "exist at baseline show `–`.",
        "",
        *(baseline_table(base, final) if base else ["*No baseline scorecard.*"]),
        "",
        "### Detection hardening (H01)",
        "",
        *h01_section(results),
        "",
        *h03_section_lines(),
        "## End-to-end replay (T05)",
        "",
        "Every demo target's scenario replayed three times through M13's headless demo "
        "(instrument, run, sense) in fresh throwaway servers, once with the decision service "
        "serving the trained model and once on the rule fallback. A target passes when every "
        "run fires all its expected sensors and its findings (scenario session, sensor, label, "
        "endpoint, severity, occurrences) are identical across runs. A finding's step number "
        "(its position in the session) is compared too and reported: SDK and proxy spans "
        "arrive concurrently, so it can shift by a few positions without the finding changing. "
        "Weakened: the injection sensor switched off in the sensor config "
        "(`$TELLTALE_SENSORS_CONFIG`) must fail every scenario that expects injection.",
        "",
        *e2e_section(final),
        "",
        "## Weakened systems",
        "",
        "Each suite has deliberately broken variants that must score lower; if a score didn't "
        "drop, the eval would not be measuring anything.",
        "",
        *weakened_table(final),
        "",
        "## Dev vs held-out",
        "",
        *heldout_section(results),
        "",
        *agent_section(),
        GAPS.read_text(encoding="utf-8").strip(),
        "",
        "### Targets not met in the final dev results",
        "",
        *known_gap_list(final, targets),
        "",
        "---",
        "*Generated by `make evals-doc` (`python -m telltale_evals.evalsdoc`) from "
        "`evals/results/`; do not edit by hand (edit `evals/evals_intro.md`, "
        "`evals/evals_gaps.md` or `evals/targets.yaml`).*",
    ]
    return "\n".join(parts) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="telltale_evals.evalsdoc", description=__doc__.split("\n")[0])
    ap.add_argument("--baseline", default=None, help="baseline scorecard date (default: earliest)")
    ap.add_argument("--out", type=Path, default=OUT)
    ap.add_argument("--results", type=Path, default=RESULTS_DIR)
    ap.add_argument("--check", action="store_true", help="exit 1 when EVALS.md is stale")
    args = ap.parse_args(argv)
    text = render(args.results, args.baseline)
    if args.check:
        current = args.out.read_text(encoding="utf-8") if args.out.is_file() else ""
        if current != text:
            print(f"{args.out} is stale: run `make evals-doc`")
            return 1
        print(f"{args.out} is current")
        return 0
    args.out.write_text(text, encoding="utf-8")
    print(f"EVALS.md → {args.out}")
    return 0


__all__ = ["main", "merged_latest", "render"]

if __name__ == "__main__":
    raise SystemExit(main())
