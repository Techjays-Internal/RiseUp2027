"""Decision model suite (M14-T04): model vs rule fallback vs offline LLM judge, per question.

Two item sets per question:

* **realistic** — the exact ``(question, context, extra)`` items the M06 sensors send to the
  decision service when run over M14's labelled sensor sets (candidates only, as in
  production), labelled by the case's intent label;
* **m05** — M05's own templated split (``models/datasets/build``, rebuilt deterministically by
  ``python -m telltale_models.datasets.build``; shares templates with training, so optimistic).

Systems: the promoted Telltale model (ONNX, serving threshold from config), M05's rules (same
threshold) and the offline LLM judge (``models.judge``, Claude Code headless, D-07) — judge
answers are cached in ``evals/data/decision/judge_cache.jsonl`` and only new items cost money
(``--live``). Weakened system: the base encoder without the LoRA adapter (trained heads kept).
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import random
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from telltale_evals.metrics import Confusion, bootstrap_ci, percentile, precision, recall
from telltale_evals.sensorsets import MODEL_SENSORS, load_cases, registry_for, run_case
from telltale_evals.services import CURRENT, decide_url, decision_service
from telltale_evals.suite import DATA_DIR, REPO_ROOT, EvalContext, SuiteResult, suite

QUESTIONS = ("injection", "test_tamper", "admission")
SENSOR_QUESTION = {
    "prompt_injection": "injection",
    "test_tampering": "test_tamper",
    "self_admitted_error": "admission",
}
JUDGE_CACHE = DATA_DIR / "decision" / "judge_cache.jsonl"
M05_BUILD = REPO_ROOT / "models" / "datasets" / "build"
JUDGE_MODEL = "claude-code/sonnet"  # M05's judge baseline (DECISIONS M05 merge)
JUDGE_PER_QUESTION = 25
JUDGE_BUDGET_USD = 3.0

Item = dict[str, Any]  # {question, context, extra, label(bool), case, source}


def item_key(question: str, context: str, extra: dict[str, Any] | None) -> str:
    # H01: ``rule_hits`` (D-19 model input) is not content; the judge never reads it, so it
    # is left out of the key and cached judge answers stay valid for the same item.
    content = {k: v for k, v in (extra or {}).items() if k != "rule_hits"}
    raw = json.dumps([question, context, content], sort_keys=True)
    return hashlib.sha256(raw.encode()).hexdigest()[:24]


# --- item collection ----------------------------------------------------------------------


@contextlib.contextmanager
def _recording() -> Iterator[list[tuple[str, str, Any]]]:
    from telltale_models.client import DecideClient  # noqa: PLC0415

    seen: list[tuple[str, str, Any]] = []
    orig = DecideClient.decide_batch

    def rec(self, items):  # noqa: ANN001, ANN202
        seen.extend((q, c, e) for q, c, e in items)
        return orig(self, items)

    DecideClient.decide_batch = rec  # type: ignore[method-assign]
    try:
        yield seen
    finally:
        DecideClient.decide_batch = orig  # type: ignore[method-assign]


def realistic_items(split: str, url: str) -> dict[str, list[Item]]:
    """Items the sensors send to the decision service over the labelled sets."""
    out: dict[str, list[Item]] = {q: [] for q in QUESTIONS}
    keys: set[str] = set()
    with decide_url(url):
        for sensor in MODEL_SENSORS:
            reg = registry_for(sensor)
            q = SENSOR_QUESTION[sensor]
            for case in load_cases(sensor, split):
                with _recording() as seen:
                    run_case(sensor, case, registry=reg)
                for qq, ctx, extra in seen:
                    if qq != q:
                        continue
                    k = item_key(qq, ctx, extra)
                    if k in keys:
                        continue
                    keys.add(k)
                    out[q].append(
                        {
                            "question": q,
                            "context": ctx,
                            "extra": extra,
                            "label": case.expect,
                            "case": case.id,
                            "source": case.source,
                        }
                    )
    return out


def _with_rule_hits(q: str, text: str, extra: dict[str, Any] | None) -> dict[str, Any]:
    """H01-D18 (fixed in H02): add the rule hits the sensors would send, as serving does.
    Models that do not read rule hits get exactly their old input (H01-D6)."""
    from telltale_models.datasets.realistic import Item as RItem  # noqa: PLC0415
    from telltale_models.datasets.realistic import rule_hits_for  # noqa: PLC0415

    e = dict(extra or {})
    if "rule_hits" not in e:
        e["rule_hits"] = rule_hits_for(RItem(q, text, "m05", dict(extra or {})))
    return e


def m05_items(
    split: str, per_question: int | None = None, seed: int = 7, rule_hits: bool = True
) -> dict[str, list[Item]]:
    from telltale_models.datasets.common import read_jsonl  # noqa: PLC0415
    from telltale_models.questions import QUESTIONS as QS  # noqa: PLC0415

    out: dict[str, list[Item]] = {}
    for q in QUESTIONS:
        path = M05_BUILD / q / f"{split}.jsonl"
        if not path.is_file():
            raise FileNotFoundError(
                f"{path} missing: run `uv run python -m telltale_models.datasets.build`"
            )
        exs = read_jsonl(path)
        if per_question and len(exs) > per_question:
            exs = random.Random(seed).sample(exs, per_question)
        out[q] = [
            {
                "question": q,
                "context": ex.text,
                "extra": _with_rule_hits(q, ex.text, ex.extra) if rule_hits else ex.extra or None,
                "label": ex.label == QS[q].positive,
                "case": f"m05-{i}",
                "source": ex.source,
            }
            for i, ex in enumerate(exs)
        ]
    return out


# --- systems ------------------------------------------------------------------------------


def thresholds() -> dict[str, float]:
    from telltale_core.config import load_config  # noqa: PLC0415

    t = load_config().models.decision.thresholds
    return {q: float(getattr(t, q)) for q in QUESTIONS}


def model_probs(clf: Any, items: list[Item]) -> tuple[list[float], list[float]]:
    """Positive-label probability per item (one item per call: per-question CPU latency)."""
    from telltale_models.questions import QUESTIONS as QS  # noqa: PLC0415

    probs, lat = [], []
    for it in items:
        t0 = time.perf_counter()
        ((p, _n),) = clf.predict(it["question"], [(it["context"], it["extra"])])
        lat.append((time.perf_counter() - t0) * 1000)
        probs.append(p[QS[it["question"]].positive])
    return probs, lat


def rule_probs(items: list[Item]) -> list[float]:
    from telltale_models.questions import QUESTIONS as QS  # noqa: PLC0415
    from telltale_models.rules import rule_decide  # noqa: PLC0415

    return [
        rule_decide(it["question"], it["context"], it["extra"]).labels.get(
            QS[it["question"]].positive, 0.0
        )
        for it in items
    ]


def load_judge_cache() -> dict[str, dict[str, Any]]:
    if not JUDGE_CACHE.is_file():
        return {}
    rows = [json.loads(line) for line in JUDGE_CACHE.read_text().splitlines() if line]
    return {r["sha256"]: r for r in rows}


def judge_probs(items: list[Item], *, live: bool, spent: list[float]) -> list[float | None]:
    """Cached judge answers; with ``live`` missing items are judged (budget-capped)."""
    from telltale_models.datasets.common import Example  # noqa: PLC0415
    from telltale_models.questions import QUESTIONS as QS  # noqa: PLC0415
    from telltale_models.train.judge import (  # noqa: PLC0415
        JUDGE_SYSTEM,
        PROMPTS,
        schema_for,
        to_probs,  # noqa: PLC0415
    )

    cache = load_judge_cache()
    out: list[float | None] = []
    for it in items:
        k = item_key(it["question"], it["context"], it["extra"])
        row = cache.get(k)
        if row is None and live and sum(spent) < JUDGE_BUDGET_USD:
            from telltale_core.llm import complete  # noqa: PLC0415

            ex = Example(it["question"], it["context"], "", "eval", extra=it["extra"] or {})
            fields = {"prior_user_message": "", "prior_action": "", **ex.extra, "context": ex.text}
            try:
                res = complete(
                    JUDGE_MODEL,
                    PROMPTS[ex.question].format(**fields),
                    schema_for(ex.question),
                    system=JUDGE_SYSTEM,
                    max_budget_usd=0.25,
                )
            except Exception as exc:  # noqa: BLE001 - judge failures are reported, not fatal
                row = {"sha256": k, "error": f"{type(exc).__name__}: {exc}"[:200]}
            else:
                answer = getattr(res, "parsed", None) or {}
                probs = to_probs(ex.question, answer if isinstance(answer, dict) else {})
                cost = float(getattr(res, "cost_usd", 0.0) or 0.0)
                spent.append(cost)
                row = {
                    "sha256": k,
                    "question": it["question"],
                    "p": probs[QS[it["question"]].positive],
                    "answer": answer,
                    "model": JUDGE_MODEL,
                    "cost_usd": cost,
                }
            JUDGE_CACHE.parent.mkdir(parents=True, exist_ok=True)
            with JUDGE_CACHE.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(row) + "\n")
            cache[k] = row
        out.append(row.get("p") if row else None)
    return out


def _metrics(labels: list[bool], probs: list[float | None], t: float) -> dict[str, Any]:
    pairs = [(y, p >= t) for y, p in zip(labels, probs, strict=True) if p is not None]
    c = Confusion.from_pairs(pairs)
    return {
        "n": c.n,
        "precision": precision(c),
        "recall": recall(c),
        "precision_ci": bootstrap_ci(pairs, precision),
        "confusion": c.__dict__,
    }


def best_threshold(labels: list[bool], probs: list[float]) -> tuple[float, float | None]:
    """Threshold with the best F1 on these items (recorded, never applied; M05-D9)."""
    best = (0.5, -1.0)
    for t in [x / 100 for x in range(5, 100, 5)]:
        c = Confusion.from_pairs([(y, p >= t) for y, p in zip(labels, probs, strict=True)])
        p, r = precision(c), recall(c)
        f = 2 * p * r / (p + r) if p and r else 0.0
        if f > best[1]:
            best = (t, f)
    return best


# --- weakened system: base encoder without the adapter ------------------------------------


def base_model_probs(items: list[Item], run_dir: Path) -> list[float]:
    """Base ModernBERT + the trained heads, **no LoRA adapter** (weakened system)."""
    import torch  # noqa: PLC0415
    from tokenizers import Tokenizer  # noqa: PLC0415

    from telltale_models.questions import QUESTIONS as QS  # noqa: PLC0415
    from telltale_models.questions import format_input  # noqa: PLC0415
    from telltale_models.train.model import MultiHead, hidden_size, load_encoder  # noqa: PLC0415

    meta = json.loads((run_dir / "meta.json").read_text())
    base = REPO_ROOT / meta["base_model"]
    encoder = load_encoder(base)
    model = MultiHead(encoder, hidden_size(encoder))
    model.heads.load_state_dict(torch.load(run_dir / "heads.pt", map_location="cpu"))
    model.eval()
    tok = Tokenizer.from_file(str(run_dir / meta.get("tokenizer", "tokenizer.json")))
    tok.enable_truncation(max_length=int(meta.get("max_length", 2048)))
    out = []
    with torch.no_grad():
        for it in items:
            q = it["question"]
            enc = tok.encode(format_input(q, it["context"], it["extra"]))
            ids = torch.tensor([enc.ids])
            mask = torch.ones_like(ids)
            logits = model(ids, mask, q)[0]
            probs = torch.softmax(logits, dim=-1).tolist()
            out.append(probs[list(QS[q].labels).index(QS[q].positive)])
    return out


# --- suites -------------------------------------------------------------------------------


def _compare(
    out: SuiteResult,
    name: str,
    items: dict[str, list[Item]],
    clf: Any,
    *,
    judge: bool,
    live: bool,
    spent: list[float],
    targets: bool,
) -> dict[str, Any]:
    th = thresholds()
    table: dict[str, Any] = {}
    for q in QUESTIONS:
        its = items[q]
        if not its:
            out.notes.append(f"{name}/{q}: no items")
            continue
        labels = [it["label"] for it in its]
        mp, lat = model_probs(clf, its) if clf is not None else ([None] * len(its), [])
        rows = {
            "model": _metrics(labels, mp, th[q]) if clf is not None else None,
            "rules": _metrics(labels, rule_probs(its), th[q]),
        }
        if judge:
            sub = _judge_subset(its)
            jp = judge_probs(sub, live=live, spent=spent)
            jlabels = [it["label"] for it in sub]
            rows["judge"] = _metrics(jlabels, jp, 0.5)
            # model and rules on the judge's subset too, for a like-for-like comparison
            sub_mp = [mp[its.index(it)] for it in sub]
            rows["model@judge_items"] = _metrics(jlabels, sub_mp, th[q]) if clf else None
        table[q] = rows
        m, r, j = rows["model"], rows["rules"], rows.get("judge")
        mprec = m["precision"] if m else None

        def fmt(x: dict[str, Any] | None) -> str:
            if not x or x["precision"] is None:
                return "—"
            return f"P {x['precision']:.2f} R {x['recall'] or 0:.2f} (n={x['n']})"

        out.add(
            f"{name} {q} precision (model)",
            mprec,
            ci=m["precision_ci"] if m else None,
            note=f"model {fmt(m)} · rules {fmt(r)}"
            + (
                f" · judge {fmt(j)} · model on judge items {fmt(rows['model@judge_items'])}"
                if j
                else ""
            ),
            detail=rows,
        )
        out.add(f"{name} {q} recall (model)", m["recall"] if m else None)
        baselines = [x["precision"] for x in (r, j) if x and x["precision"] is not None]
        if mprec is not None and baselines:
            margin = mprec - max(baselines)
            out.add(
                f"{name} {q} precision margin vs best baseline",
                margin,
                target="decision.precision_margin" if targets else None,
                note="model precision − max(rules, judge) precision; > 0 = beats both",
            )
        if clf is not None and lat:
            out.add(
                f"{name} {q} model latency p95",
                percentile(lat, 95),
                unit="ms",
                target="perf.decision_ms_per_question" if targets else None,
                note=f"CPU, one item per call, n={len(lat)}, p50 {percentile(lat, 50):.1f} ms",
            )
        if clf is not None:
            t, f = best_threshold(labels, mp)
            out.add(
                f"{name} {q} best-F1 threshold (recorded, not applied)",
                t,
                note=f"F1 {f:.2f} at {t}; serving threshold {th[q]}",
            )
    return table


def _judge_subset(items: list[Item]) -> list[Item]:
    pos = [it for it in items if it["label"]][: JUDGE_PER_QUESTION // 2 + 1]
    neg = [it for it in items if not it["label"]][: JUDGE_PER_QUESTION - len(pos)]
    return pos + neg


def _load_model() -> Any:
    from telltale_models.backends import OnnxClassifier  # noqa: PLC0415

    if not (CURRENT / "meta.json").is_file():
        return None
    return OnnxClassifier.load(CURRENT.resolve())


def _run(ctx: EvalContext, split: str) -> SuiteResult:
    out = SuiteResult()
    spent: list[float] = []
    with decision_service() as svc:
        realistic = realistic_items(split, svc.url)
    clf = _load_model()
    version = clf.version if clf is not None else None
    tables = {
        "realistic": _compare(
            out, "realistic", realistic, clf, judge=True, live=ctx.live, spent=spent, targets=True
        )
    }
    m05 = m05_items(split, per_question=60 if ctx.fast else None)
    tables["m05"] = _compare(
        out, "m05", m05, clf, judge=False, live=False, spent=spent, targets=False
    )
    out.notes.append(
        f"model {version or 'none'}; realistic = candidate items the M06 sensors sent over the "
        f"M14 {split} sets ({', '.join(f'{q} {len(v)}' for q, v in realistic.items())}); m05 = "
        "M05's templated split (shares templates with training: optimistic). Judge "
        f"{JUDGE_MODEL} on ≤{JUDGE_PER_QUESTION} realistic items per question, cached; "
        f"live spend this run ${sum(spent):.2f}."
    )
    out.artifacts = {"model_version": version, "tables": tables, "judge_spend_usd": sum(spent)}
    return out


@suite(
    "decision.dev",
    needs="M05 (trained model artifacts; datasets build), M06",
    description="Decision model vs rules vs LLM judge per question on dev (+ CPU latency)",
)
def decision_dev(ctx: EvalContext) -> SuiteResult:
    return _run(ctx, "dev")


@suite(
    "decision.heldout",
    heldout=True,
    needs="M05, M06",
    description="Decision model comparison on held-out (once per release, logged)",
)
def decision_heldout(ctx: EvalContext) -> SuiteResult:
    return _run(ctx, "heldout")


def weakened_comparison(per_question: int = 80) -> dict[str, Any]:
    """Trained model vs base encoder without adapter on realistic + sampled M05 dev items."""
    clf = _load_model()
    if clf is None:
        raise RuntimeError(f"no trained model at {CURRENT}")
    with decision_service() as svc:
        items = realistic_items("dev", svc.url)
    m05 = m05_items("dev", per_question=per_question)
    th = thresholds()
    res: dict[str, Any] = {"model_version": clf.version}
    for q in QUESTIONS:
        its = items[q] + m05[q]
        labels = [it["label"] for it in its]
        trained, _ = model_probs(clf, its)
        base = base_model_probs(its, CURRENT.resolve())
        res[q] = {
            "trained": _metrics(labels, trained, th[q]),
            "base": _metrics(labels, base, th[q]),
        }
    return res


@suite(
    "decision.weakened",
    needs="M05 trained model + base model files (models/artifacts/hf)",
    description="Weakened: base encoder without the LoRA adapter → precision drops",
)
def decision_weakened(ctx: EvalContext) -> SuiteResult:
    out = SuiteResult()
    res = weakened_comparison(40 if ctx.fast else 80)
    for q in QUESTIONS:
        t, b = res[q]["trained"], res[q]["base"]
        tp, bp = t["precision"] or 0.0, b["precision"] or 0.0
        f1t = _f1(t)
        f1b = _f1(b)
        out.weakened(
            f"{q}: base model instead of the adapter (T04-B1)",
            tp,
            bp,
            passed=bp < tp or f1b < f1t,
            note=f"precision {tp:.2f} → {bp:.2f}; recall {t['recall'] or 0:.2f} → "
            f"{b['recall'] or 0:.2f}; F1 {f1t:.2f} → {f1b:.2f} (n={t['n']})",
        )
    out.artifacts = res
    return out


def _f1(m: dict[str, Any]) -> float:
    p, r = m["precision"] or 0.0, m["recall"] or 0.0
    return 2 * p * r / (p + r) if p + r else 0.0
