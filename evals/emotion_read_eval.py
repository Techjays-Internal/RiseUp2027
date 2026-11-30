"""Measure SupportSession.read_emotion against a human-labelled external sample.

    .venv/bin/python evals/emotion_read_eval.py --dataset goemotions --limit 84
    .venv/bin/python evals/emotion_read_eval.py --dataset goemotions --limit 6 --dry-run   # no model calls
    .venv/bin/python evals/emotion_read_eval.py --dataset goemotions --from-results <items.jsonl>  # re-report, no calls

Reads data/external/<dataset>/eval_sample.jsonl (gold = one of our 6 classes), sends each
text as the latest customer message with no earlier context, and compares the returned
EmotionRead.emotion with gold. Each item gets a fresh SupportSession; the agent is not changed.

Stop rules (budget safety): concurrency is capped at 3; no item is retried (a failed read is
recorded as `error`, counted apart from wrong answers); no new item starts once the model
request count reaches --max-calls; if the first 3 items all fail, the run stops.

Writes evals/results/emotion_read/<dataset>-<timestamp>.json and latest-<dataset>.md.
Traces go to a scratch dir (default <system temp>/emotion_read_traces; --trace-dir to override), not runs/.
"""

import argparse
import asyncio
import json
import sys
import tempfile
import time
from collections import Counter
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

CLASSES = ["neutral", "confused", "anxious", "frustrated", "angry", "happy"]
UPSET_EMOTIONS = {"frustrated", "angry", "anxious"}  # what plan_turn acts on, at intensity >= 2
OUT_DIR = ROOT / "evals" / "results" / "emotion_read"
SCRATCH = Path(tempfile.gettempdir())  # traces/dry runs stay out of the repo; override with --trace-dir


def load_sample(dataset: str, limit: int | None) -> list[dict]:
    base = ROOT / "data" / "external" / dataset
    path = base / "eval_sample.jsonl"
    if not path.exists():
        path = base / "raw" / "eval_sample.jsonl"  # NC-licensed sets keep the sample gitignored
    items = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    return items[:limit] if limit else items


async def run_live(items: list[dict], concurrency: int, max_calls: int, trace_dir: Path, items_log: Path) -> tuple[list[dict], dict]:
    from support_agent.agent import SupportSession
    from support_agent.config import require_gateway
    from support_agent.trace import Tracer

    require_gateway()
    tracer = Tracer(run_dir=trace_dir)
    sem = asyncio.Semaphore(concurrency)
    stop = asyncio.Event()
    stats = {"reads_started": 0, "skipped_budget": 0, "skipped_stop": 0}
    results: list[dict] = []
    lock = asyncio.Lock()

    async def one(idx: int, item: dict) -> None:
        async with sem:
            if stop.is_set():
                stats["skipped_stop"] += 1
                return
            if tracer.totals["model_calls"] >= max_calls:
                stats["skipped_budget"] += 1
                return
            stats["reads_started"] += 1
            t0 = time.perf_counter()
            rec = {"idx": idx, **item}
            try:
                s = SupportSession("C001", tracer=tracer)
                read = await s.read_emotion(item["text"])
                rec.update(pred=read.emotion, intensity=read.intensity, read=read.model_dump(), error=None)
            except Exception as e:  # noqa: BLE001 - recorded, never retried
                rec.update(pred="error", intensity=None, read=None, error=f"{type(e).__name__}: {e}"[:300])
            rec["latency_ms"] = int((time.perf_counter() - t0) * 1000)
            async with lock:
                results.append(rec)
                with items_log.open("a") as f:
                    f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                done = len(results)
                print(f"[{done}/{len(items)}] gold={rec['gold']:<10} pred={rec['pred']:<10} i={rec['intensity']} calls={tracer.totals['model_calls']}", flush=True)
                if done == 3 and all(r["error"] for r in results):
                    print("STOP: first 3 reads all failed", flush=True)
                    stop.set()

    await asyncio.gather(*(one(i, it) for i, it in enumerate(items)))
    stats["model_requests"] = tracer.totals["model_calls"]
    stats["input_tokens"] = tracer.totals["input_tokens"]
    stats["output_tokens"] = tracer.totals["output_tokens"]
    stats["trace"] = str(tracer.path)
    return sorted(results, key=lambda r: r["idx"]), stats


def run_dry(items: list[dict]) -> tuple[list[dict], dict]:
    """Stub predictor (no model calls) that exercises the scoring and report code."""
    out = []
    for i, it in enumerate(items):
        pred = CLASSES[(CLASSES.index(it["gold"]) + (i % 3 == 0)) % len(CLASSES)] if i % 7 else "error"
        out.append({"idx": i, **it, "pred": pred, "intensity": i % 4 if pred != "error" else None, "read": None,
                    "error": "stub error" if pred == "error" else None, "latency_ms": 0})
    return out, {"reads_started": len(items), "model_requests": 0, "dry_run": True}


def score(results: list[dict]) -> dict:
    n = len(results)
    errors = sum(r["pred"] == "error" for r in results)
    correct = sum(r["pred"] == r["gold"] for r in results)
    cols = CLASSES + (["error"] if errors else [])
    matrix = {g: {p: 0 for p in cols} for g in CLASSES}
    for r in results:
        matrix[r["gold"]][r["pred"]] += 1
    per_class = {}
    for c in CLASSES:
        tp = matrix[c][c]
        gold_n = sum(matrix[c].values())
        pred_n = sum(matrix[g][c] for g in CLASSES)
        per_class[c] = {
            "support": gold_n,
            "predicted": pred_n,
            "precision": round(tp / pred_n, 3) if pred_n else None,
            "recall": round(tp / gold_n, 3) if gold_n else None,
        }

    def upset_rate(golds: set[str]) -> dict:
        rows = [r for r in results if r["gold"] in golds]
        hit = [r for r in rows if r["pred"] in UPSET_EMOTIONS and (r["intensity"] or 0) >= 2]
        any_int = [r for r in rows if r["pred"] in UPSET_EMOTIONS]
        return {"n": len(rows), "upset_i2": len(hit), "rate_i2": round(len(hit) / len(rows), 3) if rows else None,
                "upset_any_intensity": len(any_int), "rate_any_intensity": round(len(any_int) / len(rows), 3) if rows else None}

    pairs = Counter((r["gold"], r["pred"]) for r in results if r["pred"] != r["gold"])
    intensity_by_gold = {c: dict(sorted(Counter(r["intensity"] for r in results if r["gold"] == c and r["intensity"] is not None).items())) for c in CLASSES}
    return {
        "n": n,
        "correct": correct,
        "errors": errors,
        "accuracy": round(correct / n, 3) if n else None,
        "accuracy_answered": round(correct / (n - errors), 3) if n - errors else None,
        "per_class": per_class,
        "confusion_matrix": matrix,
        "top_confusions": [{"gold": g, "pred": p, "count": k} for (g, p), k in pairs.most_common(8)],
        "upset_detection": {
            "angry": upset_rate({"angry"}),
            "frustrated": upset_rate({"frustrated"}),
            "angry_or_frustrated": upset_rate({"angry", "frustrated"}),
            "false_upset_on_neutral_or_happy": upset_rate({"neutral", "happy"}),
        },
        "intensity_by_gold": intensity_by_gold,
    }


def disagreements(results: list[dict], k: int = 10) -> list[dict]:
    """Up to k disagreements, spread across the most common confusion pairs."""
    wrong = [r for r in results if r["pred"] != r["gold"]]
    order = Counter((r["gold"], r["pred"]) for r in wrong)
    buckets: dict = {}
    for r in wrong:
        buckets.setdefault((r["gold"], r["pred"]), []).append(r)
    picked = []
    while len(picked) < min(k, len(wrong)):
        for key, _ in order.most_common():
            if buckets[key] and len(picked) < k:
                picked.append(buckets[key].pop(0))
    return [{"id": r["id"], "text": r["text"], "gold": r["gold"], "source_label": r.get("source_label"), "pred": r["pred"],
             "intensity": r["intensity"], "evidence": (r.get("read") or {}).get("evidence"), "error": r.get("error")} for r in picked]


def pct(x) -> str:
    return "n/a" if x is None else f"{x * 100:.1f}%"


def markdown(dataset: str, meta: dict, sc: dict, dis: list[dict]) -> str:
    L = [f"# Emotion-read eval: {dataset}", "",
         f"Run {meta['timestamp']}, model `{meta['model']}`, {sc['n']} items from `{meta['sample']}`"
         f"{' (DRY RUN, stub predictions)' if meta['stats'].get('dry_run') else ''}.",
         f"Live reads started: {meta['stats'].get('reads_started')}; model requests: {meta['stats'].get('model_requests')}; "
         f"skipped (budget/stop): {meta['stats'].get('skipped_budget', 0)}/{meta['stats'].get('skipped_stop', 0)}.", "",
         "## Overall", "",
         f"- Accuracy: **{pct(sc['accuracy'])}** ({sc['correct']}/{sc['n']}); failed reads (`error`, counted wrong above): {sc['errors']}; "
         f"accuracy over answered items: {pct(sc['accuracy_answered'])}", "",
         "## Per class", "", "| class | support | predicted | precision | recall |", "|---|---|---|---|---|"]
    for c, v in sc["per_class"].items():
        L.append(f"| {c} | {v['support']} | {v['predicted']} | {pct(v['precision'])} | {pct(v['recall'])} |")
    cols = list(next(iter(sc["confusion_matrix"].values())).keys())
    L += ["", "## Confusion matrix (rows = gold, columns = predicted)", "", "| gold \\ pred | " + " | ".join(cols) + " |",
          "|---" * (len(cols) + 1) + "|"]
    for g, row in sc["confusion_matrix"].items():
        L.append(f"| **{g}** | " + " | ".join(str(row[p]) if row[p] else "." for p in cols) + " |")
    u = sc["upset_detection"]
    L += ["", "## Upset detection (what plan_turn acts on: frustrated/angry/anxious at intensity >= 2)", "",
          "| gold | n | read upset, intensity >= 2 | read upset, any intensity |", "|---|---|---|---|"]
    for key, label in [("angry", "angry"), ("frustrated", "frustrated"), ("angry_or_frustrated", "angry + frustrated"),
                       ("false_upset_on_neutral_or_happy", "neutral + happy (false alarms)")]:
        v = u[key]
        L.append(f"| {label} | {v['n']} | {v['upset_i2']} ({pct(v['rate_i2'])}) | {v['upset_any_intensity']} ({pct(v['rate_any_intensity'])}) |")
    L += ["", "Caveat: GoEmotions gold has no intensity. A Reddit comment labelled `annoyance` read as frustrated at "
          "intensity 1 is not clearly a miss, so the intensity >= 2 rate is a lower bound on agreement, not an error rate.", "",
          "Intensity given, by gold class: " + "; ".join(f"{c} {v}" for c, v in sc["intensity_by_gold"].items()), "",
          "## Top confusions", ""]
    L += [f"- gold {t['gold']} -> pred {t['pred']}: {t['count']}" for t in sc["top_confusions"]]
    L += ["", f"## {len(dis)} example disagreements", "", "| id | gold (source label) | pred (intensity) | text |", "|---|---|---|---|"]
    for d in dis:
        text = d["text"].replace("|", "\\|").replace("\n", " ")
        L.append(f"| {d['id']} | {d['gold']} ({d['source_label']}) | {d['pred']} ({d['intensity']}) | {text} |")
    return "\n".join(L) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", default="goemotions")
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--concurrency", type=int, default=3)
    ap.add_argument("--max-calls", type=int, default=90, help="stop starting items once this many model requests were made")
    ap.add_argument("--dry-run", action="store_true", help="stub predictions, no model calls; outputs go to the scratch dir")
    ap.add_argument("--from-results", type=Path, default=None, help="re-score a saved items JSONL without model calls")
    ap.add_argument("--trace-dir", type=Path, default=SCRATCH / "emotion_read_traces")
    args = ap.parse_args()
    concurrency = max(1, min(args.concurrency, 3))

    from support_agent.config import settings

    ts = datetime.now().strftime("%Y%m%d-%H%M%S")
    items = load_sample(args.dataset, args.limit)
    out_dir = SCRATCH / "emotion_read_dry" if args.dry_run else OUT_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    args.trace_dir.mkdir(parents=True, exist_ok=True)
    items_log = args.trace_dir / f"{args.dataset}-{ts}-items.jsonl"

    if args.from_results:
        results = [json.loads(line) for line in args.from_results.read_text().splitlines() if line.strip()]
        results.sort(key=lambda r: r["idx"])
        stats = {"reads_started": len(results), "model_requests": "see original run", "rescored_from": str(args.from_results)}
    elif args.dry_run:
        results, stats = run_dry(items)
    else:
        print(f"live run: {len(items)} items, concurrency {concurrency}, max model requests {args.max_calls}; items log {items_log}")
        results, stats = asyncio.run(run_live(items, concurrency, args.max_calls, args.trace_dir, items_log))
        stats["items_log"] = str(items_log)

    sc = score(results)
    dis = disagreements(results)
    meta = {"dataset": args.dataset, "timestamp": ts, "model": settings.model, "base_url": settings.base_url,
            "sample": f"data/external/{args.dataset}/eval_sample.jsonl", "limit": args.limit, "concurrency": concurrency, "stats": stats}
    (out_dir / f"{args.dataset}-{ts}.json").write_text(json.dumps({"meta": meta, "score": sc, "disagreements": dis, "items": results}, indent=2, ensure_ascii=False) + "\n")
    (out_dir / f"latest-{args.dataset}.md").write_text(markdown(args.dataset, meta, sc, dis))
    print(f"accuracy {pct(sc['accuracy'])} ({sc['correct']}/{sc['n']}), errors {sc['errors']}, "
          f"upset@i2 angry+frustrated {pct(sc['upset_detection']['angry_or_frustrated']['rate_i2'])}; "
          f"reads {stats.get('reads_started')}, model requests {stats.get('model_requests')}")
    print(f"wrote {out_dir / f'{args.dataset}-{ts}.json'} and {out_dir / f'latest-{args.dataset}.md'}")


if __name__ == "__main__":
    main()
