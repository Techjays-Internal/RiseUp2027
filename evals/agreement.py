"""How often the judge agrees with hand labels: accuracy and Cohen's kappa per criterion, and
every disagreement listed, so the rubric can be fixed where the judge reads it differently.

    uv run python -m evals.suite agreement --live     # the LLM judge (gemini-3.6-flash)
    uv run python -m evals.suite agreement            # the rule-based stand-in, offline

The samples in evals/data/judge_labels.json are real replies from the Week 3 baseline run and
replies with a flaw put in on purpose (so every criterion has failures to find), each labelled
pass or fail on every criterion before the judge ever graded it.
"""

from evals.judge import CRITERIA
from evals.paths import DATA_DIR, read_json
from evals.stats import accuracy, cohen_kappa

LABELS = DATA_DIR / "judge_labels.json"


def load_labels() -> dict:
    return read_json(LABELS)


def score(samples: list[dict], verdicts: list[dict]) -> dict:
    """Agreement per criterion and overall (all criterion labels pooled), and the disagreements."""
    pairs = [(s, v) for s, v in zip(samples, verdicts, strict=True) if v and v.get("criteria")]
    per, pooled_h, pooled_j, disagreements = {}, [], [], []
    for c in CRITERIA:
        human = [s["labels"][c] for s, _ in pairs]
        judge = [v["criteria"][c]["pass"] for _, v in pairs]
        pooled_h += human
        pooled_j += judge
        per[c] = {
            "n": len(human),
            "accuracy": accuracy(human, judge),
            "kappa": cohen_kappa(human, judge),
            "human_fails": human.count(False),
            "judge_fails": judge.count(False),
        }
        for (s, v), h, j in zip(pairs, human, judge, strict=True):
            if h != j:
                disagreements.append(
                    {
                        "sample": s["id"],
                        "criterion": c,
                        "human": h,
                        "judge": j,
                        "reason": v["criteria"][c]["reason"],
                    }
                )
    overall = {
        "n": len(pooled_h),
        "accuracy": accuracy(pooled_h, pooled_j),
        "kappa": cohen_kappa(pooled_h, pooled_j),
    }
    order = {c: i for i, c in enumerate(CRITERIA)}
    disagreements.sort(key=lambda d: (order[d["criterion"]], d["sample"]))
    return {
        "per_criterion": per,
        "overall": overall,
        "disagreements": disagreements,
        "unjudged": [
            s["id"] for s, v in zip(samples, verdicts, strict=True) if not (v and v.get("criteria"))
        ],
    }


async def run(judge, samples: list[dict]) -> list[dict | None]:
    import time

    out = []
    for s in samples:
        t0 = time.perf_counter()
        try:
            verdict = await judge.grade(s["transcript"])
        except Exception as e:  # recorded as unjudged, never dropped silently
            verdict = {"error": f"{type(e).__name__}: {str(e)[:120]}", "criteria": None}
        verdict["latency_ms"] = round((time.perf_counter() - t0) * 1000, 1)
        out.append(verdict)
    return out


def _f(x) -> str:
    return "n/a" if x is None else f"{x:.2f}"


def to_markdown(out: dict) -> str:
    lines = [
        f"# Judge agreement with hand labels: {out['judge']}",
        "",
        f"- Date: {out.get('date') or 'n/a'}; rubric {out['rubric_version']}; {out['samples']} samples, "
        "labelled by "
        f"{out['labeled_by']} ({out['status']})",
        f"- Overall (every criterion label pooled, n={out['overall']['n']}): "
        f"accuracy {_f(out['overall']['accuracy'])}, "
        f"Cohen's kappa {_f(out['overall']['kappa'])}",
        f"- Judge cost: {'n/a' if out.get('cost_usd') is None else f'${out["cost_usd"]:.4f}'}; latency "
        f"{'n/a' if out.get('latency_ms_mean') is None else f'{out["latency_ms_mean"] / 1000:.1f} s'} a call"
        + (f"; judge version {out['judge_version']}" if out.get("judge_version") else "")
        + (f"; git commit `{out['git_commit']}`" if out.get("git_commit") else ""),
        "",
        "| Criterion | n | Accuracy | Cohen's kappa | Hand-label fails | Judge fails |",
        "|---|---|---|---|---|---|",
        *[
            f"| {c} | {v['n']} | {_f(v['accuracy'])} | {_f(v['kappa'])} | {v['human_fails']} "
            f"| {v['judge_fails']} |"
            for c, v in out["per_criterion"].items()
        ],
        "",
        f"## Every disagreement ({len(out['disagreements'])})",
        "",
        "| Sample | Criterion | Hand label | Judge | Judge's reason |",
        "|---|---|---|---|---|",
        *[
            f"| {d['sample']} | {d['criterion']} | {'pass' if d['human'] else 'fail'} "
            f"| {'pass' if d['judge'] else 'fail'} "
            f"| {d['reason'].replace('|', '/')} |"
            for d in out["disagreements"]
        ],
    ]
    if out.get("unjudged"):
        lines += ["", f"Unjudged (the judge failed): {', '.join(out['unjudged'])}"]
    return "\n".join(lines) + "\n"
