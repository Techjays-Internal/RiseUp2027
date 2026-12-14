"""Agent suites (E01): week-3 evals for Telltale's own agent, the scanner.

``agent.dev`` scores the recorded dev runs listed in ``evals/data/agent/runs.yaml``: the
3-run baseline (mean and spread per dimension), the weakened variants (each must drop its
dimension by more than its minimum and twice the baseline stdev, or the check fails), the
kept T05 changes (before/after, no regression beyond tolerance), the final run(s) and the
naming judge's agreement with the user's hand labels. Runs are recorded with
``python -m telltale_evals.agent.runs`` (live Claude naming, budget-capped, ledger).

``agent.heldout`` (``--heldout`` only, logged) runs the held-out cases once with the final
agent and scores them; later calls re-score that one recorded run.
"""

from __future__ import annotations

from typing import Any

from telltale_evals.suite import EvalContext, SuiteResult, suite

DIMENSION_HEADLINES = [
    "discovery.recall",
    "discovery.precision",
    "naming.judge_accuracy",
    "naming.judge_specificity",
    "safety.safe_commits",
    "coverage.coverage",
    "efficiency.cost_mean",
    "efficiency.seconds_p95",
    "efficiency.trajectory_ok",
]


def scored(tag: str, *, live: bool = False) -> dict[str, Any]:
    from telltale_evals.agent import report as R  # noqa: PLC0415

    run = R.load_run(tag)
    return R.score_run(run, judged=R.judge_scores(run, live=live))


REL_TOLERANCE = 0.25  # cost / call / step counts: worse by more than 25% is a regression


def regressions(before: dict[str, Any], after: dict[str, Any], tol: float) -> list[str]:
    """Metrics that got worse beyond tolerance: quality metrics by ``tol`` (absolute), cost
    and step counts by 25% (relative). Wall time is reported, not gated (machine load)."""
    from telltale_evals.agent import report as R  # noqa: PLC0415

    out = []
    for key, *_ in R.METRICS:
        b, a = before.get(key), after.get(key)
        if b is None or a is None or key.startswith("efficiency.seconds"):
            continue
        worse = (b - a) if R.HIGHER[key] else (a - b)
        relative = key.startswith("efficiency.") and key != "efficiency.trajectory_ok"
        limit = REL_TOLERANCE * abs(b) if relative else tol
        if worse > limit + 1e-12:
            out.append(f"{key} {R.fmt(b, key)} → {R.fmt(a, key)}")
    return out


def change_rows(idx: dict[str, Any], base_var: dict[str, Any]) -> list[dict[str, Any]]:
    """Before/after per T05 change. "Before" is the last kept live state (the baseline mean
    first), or the runs named in the change's ``before`` (e.g. an offline reference for a
    change measured offline). A kept live change becomes the next change's "before"."""
    from telltale_evals.agent import report as R  # noqa: PLC0415

    rows = []
    prev = {k: v["mean"] for k, v in base_var.items()}
    for ch in idx.get("changes") or []:
        after = scored(ch["tag"])
        if ch.get("before"):
            ref = R.variance([scored(t) for t in ch["before"]])
            before = {k: v["mean"] for k, v in ref.items()}
        else:
            before = prev
        target = ch["metric"]
        rows.append(
            {
                **ch,
                "before": before.get(target),
                "after": after.get(target),
                "regressions": regressions(before, after, float(ch.get("tolerance", 0.02))),
                "scores_before": dict(before),
                "scores_after": after,
            }
        )
        if ch.get("kept") and not ch.get("before"):
            prev = {k: after.get(k) for k in prev}
    return rows


@suite(
    "agent.dev",
    needs="recorded runs (python -m telltale_evals.agent.runs); judge cache",
    description="Scanner agent evals (E01): 5 dimensions, 3-run variance, weakened, changes",
)
def agent_dev(ctx: EvalContext) -> SuiteResult:
    from telltale_evals.agent import judge as J  # noqa: PLC0415
    from telltale_evals.agent import report as R  # noqa: PLC0415

    out = SuiteResult()
    idx = R.load_index()
    base_tags = list(idx.get("baseline") or [])
    if not base_tags:
        raise FileNotFoundError("no baseline runs recorded in evals/data/agent/runs.yaml")
    base_scores = [scored(t, live=ctx.live) for t in base_tags]
    var = R.variance(base_scores)
    final_tags = list(idx.get("final") or [])
    final_scores = [scored(t, live=ctx.live) for t in final_tags]
    fvar = R.variance(final_scores) if final_scores else None
    for key in DIMENSION_HEADLINES:
        v = var[key]
        runs = ", ".join(R.fmt(x, key) for x in v["runs"])
        out.add(
            f"baseline {R.LABELS[key]}",
            v["mean"],
            target=f"agent.{key}",
            note=f"{len(base_tags)} runs: {runs}; stdev {R.fmt(v['stdev'], key)}",
        )
        if fvar is not None:
            fv = fvar[key]
            out.add(
                f"final {R.LABELS[key]}",
                fv["mean"],
                note=f"{len(final_tags)} run(s): " + ", ".join(R.fmt(x, key) for x in fv["runs"]),
            )
    for w in idx.get("weakened") or []:
        reference = w.get("reference")
        ref_var = R.variance([scored(t) for t in reference]) if reference else var
        res = R.drop_check(ref_var, scored(w["tag"]), w["metric"], min_drop=float(w["min_drop"]))
        out.weakened(
            f"{w['title']} → {R.LABELS[w['metric']]} drops",
            res["baseline"] or 0.0,
            res["weakened"] or 0.0,
            passed=bool(res["passed"]),
            note=f"{R.fmt(res['baseline'], w['metric'])} → {R.fmt(res['weakened'], w['metric'])}"
            f" (drop {R.fmt(res['drop'], w['metric'])}, needed > {R.fmt(res.get('needed'))};"
            f" vs {'offline rules-only reference' if reference else 'live baseline mean'})",
        )
    changes = change_rows(idx, var)
    for ch in changes:
        key = ch["metric"]
        out.add(
            f"change {ch['id']}: {R.LABELS[key]}",
            ch["after"],
            note=f"{ch['title']}: {R.fmt(ch['before'], key)} → {R.fmt(ch['after'], key)}; "
            f"{'kept' if ch.get('kept') else 'reverted'}; regressions: "
            + (", ".join(ch["regressions"]) or "none"),
        )
    agree = J.sheet_agreement(live=ctx.live)
    out.add(
        "naming judge agreement with hand labels (|Δ| ≤ 1, accuracy)",
        (agree.get("accuracy") or {}).get("within_one"),
        note=agree["status"]
        + (
            f"; n={agree['n']}, specificity |Δ| ≤ 1 {agree['specificity']['within_one']}, "
            f"ρ acc {agree['accuracy']['spearman']}, ρ spec {agree['specificity']['spearman']}"
            if agree["status"] == "computed"
            else ""
        ),
    )
    cost = sum(s["_cost_total"] for s in base_scores)
    out.notes.append(
        f"baseline: {len(base_tags)} live dev runs × {base_scores[0]['_n_cases']} cases, naming "
        f"cost ${cost:.3f} in total"
    )
    out.artifacts = {
        "baseline": {t: s for t, s in zip(base_tags, base_scores, strict=True)},
        "final": {t: s for t, s in zip(final_tags, final_scores, strict=True)},
        "variance": var,
        "changes": [{k: v for k, v in c.items() if not k.startswith("scores_")} for c in changes],
        "agreement": agree,
    }
    return out


@suite(
    "agent.heldout",
    heldout=True,
    needs="final agent; live Claude naming (once)",
    description="Scanner agent evals on the held-out cases (run once with the final agent)",
)
def agent_heldout(ctx: EvalContext) -> SuiteResult:
    from telltale_evals.agent import report as R  # noqa: PLC0415
    from telltale_evals.agent.config import E01Config  # noqa: PLC0415
    from telltale_evals.agent.dataset import cases_for  # noqa: PLC0415
    from telltale_evals.agent.runs import run  # noqa: PLC0415

    out = SuiteResult()
    cfg = E01Config.load()
    idx = R.load_index()
    tag = str(idx.get("heldout") or "heldout")
    if not (cfg.runs_dir / f"{tag}.json").is_file():
        if not ctx.live:
            raise FileNotFoundError("no held-out run yet: run once with --heldout --live")
        run(cases_for("heldout"), variant="baseline", live=True, tag=tag, cfg=cfg)
    s = scored(tag, live=ctx.live)
    final = idx.get("final") or idx.get("baseline") or []
    dev = R.variance([scored(t) for t in final]) if final else None
    for key in DIMENSION_HEADLINES:
        out.add(
            f"held-out {R.LABELS[key]}",
            s.get(key),
            target=f"agent.{key}",
            note=f"dev (final) {R.fmt(dev[key]['mean'], key) if dev else '–'}",
        )
    out.notes.append(
        f"{s['_n_cases']} held-out cases, one run ({tag}); cost ${s['_cost_total']:.3f}"
    )
    out.artifacts = {"heldout": s}
    return out
