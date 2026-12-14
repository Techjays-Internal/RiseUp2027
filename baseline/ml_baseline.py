"""Classical ML baseline: character n-gram TF-IDF plus logistic regression, one request at a time.

    python -m baseline.ml_baseline [--split dev] [--min-flagged 3]

It sees one request's method, path and body (not the user agent, which in SR-BH separates the classes for reasons that
have nothing to do with the attack, and not the IP, the time or any other request). Trained on SR-BH rows that appear in
no case window; scored on the golden-set windows against the same keys the agent is scored on. Requests it flags are
rolled up to IPs (an IP with at least `min_flagged` flagged requests is "reported") so verdict, IP recall and IP
precision are comparable with the agent's. Request-level precision, recall and F1 are reported too.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import time

import duckdb
import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parents[1]
DB = ROOT / "data" / "srbh.duckdb"
CASES = ROOT / "evals" / "cases"
OUT = ROOT / "baseline" / "results"
TRAIN_PER_CLASS = 60_000


def request_text(df: pd.DataFrame) -> pd.Series:
    return df["method"].fillna("") + " " + df["path"].fillna("") + " " + df["body"].fillna("")


def train_model(texts, labels):
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline
    m = make_pipeline(TfidfVectorizer(analyzer="char", ngram_range=(2, 5), min_df=2, max_features=200_000, sublinear_tf=True, lowercase=True),
                      LogisticRegression(max_iter=1000, class_weight="balanced"))
    return m.fit(list(texts), list(labels))


def flagged_ips(df: pd.DataFrame, flags: pd.Series, min_flagged: int = 3) -> set[str]:
    counts = df.loc[flags.values, "src_ip"].value_counts()
    return set(counts[counts >= min_flagged].index)


def grade_case(key: dict, df: pd.DataFrame, flags: pd.Series, min_flagged: int = 3) -> dict:
    truth = set(key.get("attack_request_ids", []))
    flagged = set(df.loc[flags.values, "request_id"])
    tp, fp, fn = len(flagged & truth), len(flagged - truth), len(truth - flagged)
    reported = sorted(flagged_ips(df, flags, min_flagged))
    attackers = set(key.get("attacker_ips", []))
    expects_attack = "attack" in key["expected_verdicts"] and "benign" not in key["expected_verdicts"]
    verdict = "attack" if reported else "benign"
    return {"tp": tp, "fp": fp, "fn": fn, "reported_ips": reported,
            "ip_recall": len(attackers & set(reported)) / len(attackers) if attackers else None,
            "ip_precision": len(attackers & set(reported)) / len(reported) if reported else None,
            "verdict": verdict, "verdict_correct": verdict in key["expected_verdicts"],
            "false_alarm": (not expects_attack) and verdict == "attack"}


def summarise_cases(rows: list[dict]) -> dict:
    """Case-level IP recall and precision, defined as in evals/scorecard.py: averaged over attack cases only, and an attack
    case where nothing was reported scores precision 0 (not skipped)."""
    att = [r for r in rows if r["ip_recall"] is not None]
    return {"ip_recall": round(sum(r["ip_recall"] for r in att) / len(att), 4) if att else None,
            "ip_precision": round(sum(r["ip_precision"] or 0.0 for r in att) / len(att), 4) if att else None}


def case_dirs(split: str) -> list[pathlib.Path]:
    return sorted(p for p in (CASES / split).iterdir() if p.is_dir())


def training_frame(per_class: int = TRAIN_PER_CLASS, seed: int = 7) -> tuple[pd.Series, pd.Series]:
    """SR-BH rows that are in no golden-set window (dev or held-out), half normal and half attack, deterministic by hash."""
    used = set()
    for split in ("dev", "heldout"):
        for d in case_dirs(split):
            used |= set(duckdb.sql(f"select request_id from '{d / 'window.parquet'}'").df()["request_id"])
    con = duckdb.connect(str(DB), read_only=True)
    con.register("used", pd.DataFrame({"request_id": sorted(used)}))
    frames = []
    for label, cond in ((0, "a.normal AND r.method IN ('GET','POST','HEAD')"), (1, "NOT a.normal")):
        frames.append(con.execute(f"""SELECT r.method, r.path, r.body, {label} AS y FROM requests r JOIN answers a USING (request_id)
            WHERE {cond} AND r.request_id NOT IN (SELECT request_id FROM used)
            ORDER BY hash(r.request_id || '{seed}') LIMIT {per_class}""").df())
    df = pd.concat(frames, ignore_index=True)
    return request_text(df), df["y"]


def evaluate(split: str = "dev", min_flagged: int = 3, per_class: int = TRAIN_PER_CLASS) -> dict:
    t0 = time.time()
    X, y = training_frame(per_class)
    model = train_model(X, y)
    train_s = time.time() - t0
    rows, total_req, predict_s = [], 0, 0.0
    for d in case_dirs(split):
        key = json.loads((d / "answer.json").read_text())
        df = duckdb.sql(f"select * from '{d / 'window.parquet'}'").df()
        t = time.time()
        flags = pd.Series(model.predict(request_text(df)) == 1, index=df.index) if len(df) else pd.Series([], dtype=bool)
        predict_s += time.time() - t
        total_req += len(df)
        rows.append({"case": d.name, "n_requests": len(df), **grade_case(key, df, flags, min_flagged)})
    tp, fp, fn = (sum(r[k] for r in rows) for k in ("tp", "fp", "fn"))
    prec, rec = tp / (tp + fp) if tp + fp else 0.0, tp / (tp + fn) if tp + fn else 0.0
    s = summarise_cases(rows)
    return {"model": "char 2-5gram tfidf + logistic regression", "split": split, "min_flagged": min_flagged, "train_rows": len(X), "cases": len(rows),
            "request_level": {"precision": round(prec, 4), "recall": round(rec, 4), "f1": round(2 * prec * rec / (prec + rec), 4) if prec + rec else 0.0, "tp": tp, "fp": fp, "fn": fn},
            "verdict_accuracy": round(sum(r["verdict_correct"] for r in rows) / len(rows), 4),
            "ip_recall": s["ip_recall"], "ip_precision": s["ip_precision"],
            "false_alarm_cases": [r["case"] for r in rows if r["false_alarm"]],
            "train_seconds": round(train_s, 1), "predict_seconds": round(predict_s, 2), "requests_scored": total_req,
            "requests_per_second": round(total_req / predict_s) if predict_s else None,
            "cost_per_1000_requests_usd": 0.0, "results": rows}


def render(r: dict) -> str:
    q = r["request_level"]
    return (f"{r['model']} on {r['cases']} {r['split']} cases (trained on {r['train_rows']} SR-BH rows in no case window)\n"
            f"request level: precision {q['precision']}  recall {q['recall']}  F1 {q['f1']}  (tp {q['tp']}, fp {q['fp']}, fn {q['fn']})\n"
            f"case level (IP reported at >= {r['min_flagged']} flagged requests): verdict accuracy {r['verdict_accuracy']}, "
            f"IP recall {r['ip_recall']}, IP precision {r['ip_precision']}; benign windows flagged: {r['false_alarm_cases'] or 'none'}\n"
            f"speed: {r['requests_per_second']} requests/s ({r['requests_scored']} scored in {r['predict_seconds']} s; training {r['train_seconds']} s); cost about $0 per 1,000 requests")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", default="dev")
    ap.add_argument("--min-flagged", type=int, default=3)
    ap.add_argument("--per-class", type=int, default=TRAIN_PER_CLASS)
    a = ap.parse_args()
    res = evaluate(a.split, a.min_flagged, a.per_class)
    print(render(res))
    OUT.mkdir(exist_ok=True)
    (OUT / f"ml-{a.split}.json").write_text(json.dumps(res, indent=2))
