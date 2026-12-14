"""E01-T06: the "Agent evals" sections of ``EVALS.md`` (rendered by ``make evals-doc``).

Everything comes from committed data: ``evals/data/agent/{dataset,split,runs}.yaml``, the run
records in ``evals/data/agent/runs/``, the judge cache, the user's review sheet, the rubric
iterations and ``evals/results/heldout_log.jsonl``. The hand-written known gaps live in
``evals/agent_gaps.md``. Rendering makes no LLM call (uncached names stay unjudged).
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Any

from telltale_evals.suite import EVALS_DIR, HELDOUT_LOG

GAPS = EVALS_DIR / "agent_gaps.md"
E01_SUITES = ("agent.heldout",)


def heldout_uses(log: Path = HELDOUT_LOG) -> list[dict[str, Any]]:
    if not log.is_file():
        return []
    rows = [json.loads(x) for x in log.read_text(encoding="utf-8").splitlines() if x.strip()]
    return [r for r in rows if r.get("suite") in E01_SUITES]


def _scores(tag: str) -> dict[str, Any]:
    from telltale_evals.agent import report as R  # noqa: PLC0415

    run = R.load_run(tag)
    return R.score_run(run, judged=R.judge_scores(run, live=False))


def _cell(x: Any) -> str:
    return str(x).replace("|", "/").replace("\n", " ")


def section() -> list[str]:  # noqa: PLR0915 - one linear page
    from telltale_evals.agent import judge as J  # noqa: PLC0415
    from telltale_evals.agent import report as R  # noqa: PLC0415
    from telltale_evals.agent.dataset import load_cases, load_split  # noqa: PLC0415

    idx = R.load_index()
    cases = load_cases()
    split = load_split()
    counts = split["counts"]
    out = [
        "## Agent evals: the scanner (E01, week 3)",
        "",
        "Telltale's own **agent** is the scanner (LangGraph loop + `telltale_core.llm`). Its "
        "evals are separate from the sensor evals above: 5 quality dimensions, a 54-case golden "
        "set, code graders plus an LLM judge, trajectory checks, 3-run variance, weakened "
        "agents, two evidence-backed improvements and one held-out run. Design and reasons: "
        "[`docs/agent/EVAL_DESIGN.md`](docs/agent/EVAL_DESIGN.md); judge rubric: "
        "[`docs/agent/JUDGE_RUBRIC.md`](docs/agent/JUDGE_RUBRIC.md).",
        "",
        "### What is measured and why",
        "",
        "| dimension | why it matters to the user | graded by |",
        "|---|---|---|",
        "| discovery | a missed model/tool call is a blind spot in every later finding | exact "
        "+ fuzzy match vs `GROUND_TRUTH.yaml` (code) |",
        "| naming quality | names appear in every finding; a reviewer must know what and which | "
        "LLM judge with a rubric (1–5 accuracy, specificity) + required fields + injection "
        "checks (code) |",
        "| patch safety | instrumenting must not change what the repo does | the repo's tests "
        "re-run + AST equivalence + manifest schema, on the committed branch (code) |",
        "| instrumentation coverage | share of real calls Telltale will actually capture | "
        "ground-truth endpoints captured in the committed tree (code) |",
        "| efficiency | time and money per repo; no wasted loop steps | wall time, LLM calls, "
        "cost; trajectory checks on the self-trace (code) |",
        "",
        f"Dataset: **{len(cases)} cases**, {sum(len(c.expected) for c in cases)} labelled "
        f"endpoints ({dict(Counter(c.category for c in cases))}); split **dev "
        f"{counts.get('dev', 0)} / held-out {counts.get('heldout', 0)}**, stratified by "
        "difficulty × category and hashed (`evals/data/agent/split.yaml`).",
        "",
    ]
    base_tags = list(idx.get("baseline") or [])
    if not base_tags:
        return [*out, "*No baseline runs recorded yet.*", ""]
    base = [_scores(t) for t in base_tags]
    var = R.variance(base)
    out += [
        "### Baseline (dev, 3 live runs) and variance",
        "",
        f"{len(base_tags)} runs of the {base[0]['_n_cases']} dev cases with live Claude naming "
        "(`claude-code/sonnet`), each a full instrument run graded on the committed branch. "
        "Cost and latency are per case.",
        "",
        *R.variance_table(var, base_tags),
        "",
    ]
    weak = idx.get("weakened") or []
    if weak:
        out += [
            "### Weakened agents (the evals can fail)",
            "",
            "Each variant must score lower on its dimension by more than its minimum and "
            "twice the baseline's run-to-run stdev; `agent.dev` fails otherwise.",
            "",
            "| variant | dimension metric | reference | weakened | drop | needed | dropped? |",
            "|---|---|---|---|---|---|---|",
        ]
        for w in weak:
            ref = R.variance([_scores(t) for t in w["reference"]]) if w.get("reference") else var
            res = R.drop_check(ref, _scores(w["tag"]), w["metric"], min_drop=float(w["min_drop"]))
            k = w["metric"]
            out.append(
                f"| {_cell(w['title'])} | {R.LABELS[k]} | {R.fmt(res['baseline'], k)}"
                f"{' (offline ref.)' if w.get('reference') else ' (live mean)'} | "
                f"{R.fmt(res['weakened'], k)} | {R.fmt(res['drop'], k)} | "
                f"{R.fmt(res.get('needed'), k)} | {'yes' if res['passed'] else '**NO**'} |"
            )
        out.append("")
        for w in weak:
            before = w.get("min_drop_before_measuring")
            if before is not None and float(before) != float(w["min_drop"]):
                out.append(
                    f"**Disclosure:** the minimum drop for *{_cell(w['title'])}* was set to "
                    f"{float(before):g} before measuring and lowered to {float(w['min_drop']):g} "
                    'after measuring (user decision, DECISIONS.md "E01 weakened-check '
                    "threshold\"). The measured drop is compared with the baseline's run-to-run "
                    "stdev in the table above."
                )
                out.append("")
    agree = J.sheet_agreement(live=False)
    version, _ = J.rubric()
    out += ["### Naming judge vs the user's hand labels", ""]
    if agree["status"] == "computed":
        a, s = agree["accuracy"], agree["specificity"]
        out += [
            f"Rubric {version}, {agree['n']} hand-labelled names (`evals/naming_review.csv`): "
            f"accuracy |judge − human| ≤ 1 on **{a['within_one']:.0%}** (Spearman "
            f"{a['spearman']}), specificity ≤ 1 on **{s['within_one']:.0%}** (Spearman "
            f"{s['spearman']}); acceptable (≥ 80% within one, or ρ ≥ 0.6): "
            f"**{agree['acceptable']}**. Iterations: `docs/agent/JUDGE_RUBRIC.md`.",
            "",
        ]
    else:
        out += [
            f"**Pending: user labels.** The agreement computation is built "
            f"(`python -m telltale_evals.agent.judge agreement`): once the user fills "
            f"`human_accuracy_1_5` / `human_specificity_1_5` in `evals/naming_review.csv` "
            f"({agree.get('rows', 20)} rows), it reports |judge − human| ≤ 1 and Spearman per "
            f"scale for rubric {version}, and each rubric iteration is recorded in "
            "`docs/agent/JUDGE_RUBRIC.md`.",
            "",
        ]
    changes = idx.get("changes") or []
    if changes:
        from telltale_evals.suites.agent import change_rows  # noqa: PLC0415

        out += [
            "### Improvements (one change at a time, dev re-run after each)",
            "",
        ]
        for ch in change_rows(idx, var):
            out += [
                f"**{ch['id']} — {_cell(ch['title'])}** "
                f"({'kept' if ch.get('kept') else 'reverted'};"
                f" failure category: {_cell(ch['category'])}; dev run `{ch['tag']}`; commit "
                f"`{ch.get('commit', '–')}`).",
                "",
                "| metric | before | after |",
                "|---|---|---|",
            ]
            for key, label, *_ in R.METRICS:
                b, a = ch["scores_before"].get(key), ch["scores_after"].get(key)
                mark = " ←" if key == ch["metric"] else ""
                out.append(f"| {label}{mark} | {R.fmt(b, key)} | {R.fmt(a, key)} |")
            out += [
                "",
                "Regressions beyond tolerance "
                f"({ch.get('tolerance', 0.02)}): " + (", ".join(ch["regressions"]) or "none") + ".",
                "",
            ]
    final_tags = list(idx.get("final") or [])
    held_tag = idx.get("heldout")
    out += ["### Baseline vs final, and held-out (run once)", ""]
    if final_tags:
        fin = R.variance([_scores(t) for t in final_tags])
        held = None
        uses = heldout_uses()
        if held_tag and uses:
            try:
                held = _scores(str(held_tag))
            except FileNotFoundError:
                held = None
        out += [
            "| dimension | metric | baseline dev (mean of 3) | final dev "
            "| held-out (final, once) |",
            "|---|---|---|---|---|",
        ]
        for key, label, _, dim in R.METRICS:
            out.append(
                f"| {dim} | {label} | {R.fmt(var[key]['mean'], key)} | "
                f"{R.fmt(fin[key]['mean'], key)} | {R.fmt(held.get(key) if held else None, key)} |"
            )
        out += [
            "",
            f"Final dev = {', '.join(f'`{t}`' for t in final_tags)}. Held-out: "
            f"{len(uses)} logged E01 run(s) in `evals/results/heldout_log.jsonl`"
            + (f" (`{held_tag}`, {held['_n_cases']} cases)." if held else "; not run yet."),
            "",
        ]
    else:
        out += ["*Final runs not recorded yet.*", ""]
    if GAPS.is_file():
        out += [GAPS.read_text(encoding="utf-8").strip(), ""]
    return out
