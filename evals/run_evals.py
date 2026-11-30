"""Score each pipeline step on masked, labelled emails: open model vs no-model baseline, accuracy, speed, cost.

    python -m evals.run_evals --steps keepskip invoice intent summary --n 300 --summary-n 30

Needs the masked data OUTSIDE this project folder (default ../email-pipeline-data, or set PIPELINE_DATA)
and a running local model (serve/start_model.ps1). Writes aggregate numbers only to
evals/results/latest-<model>.md (committed) and per-item outputs next to the data, never in the project.

Labels
  keepskip  skip = the old pipeline skipped it AND it never ended up on a load an account manager linked.
            "mattered" = it did end up on a linked load: skipping one of those is the costly mistake.
  invoice   the old pipeline's invoice flag (a paid model's decision: this measures agreement, not truth).
  intent    new load = the linked load was created after the email AND its order date is on or after it;
            existing = neither. Cases where the two signals disagree are left out.
  summary   the old pipeline's 4 summaries (paid model). Scored on facts: the numbers and dates in the
            reference that the new summary also states, and whether both leave the hauler empty.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import random
import re
import statistics

from pipeline import steps as S
from pipeline.llm import LocalLLM

HERE = os.path.dirname(os.path.abspath(__file__))
# Masked real emails live OUTSIDE the project folder, so nothing that reads this folder (a code reviewer, an
# evaluation agent) can see them. Default: a sibling folder; override with PIPELINE_DATA.
DATA = os.environ.get("PIPELINE_DATA") or os.path.join(os.path.dirname(os.path.dirname(HERE)), "email-pipeline-data")
RES = os.path.join(HERE, "results")                 # aggregate tables only (committed)
ITEMS = os.path.join(DATA, "results")               # per-item model outputs: next to the data, not in the project

# the old pipeline, one week (call counts and tokens from its usage log), list price $0.10/M in,
# $0.01/M cached, $0.50/M out for its cheap model (third-party price trackers, Dec 2026)
V1_WEEK = {  # step: (calls, prompt M, cached M, output M)
    "keepskip": (28476 + 63, 145.6, 139.0, 3.3),
    "intent": (25210, 100.2, 58.7, 7.8),          # part of its relevance routing call
    "invoice": (2710 + 1194, 7.6, 1.5, 1.8),
    "summary": (12290, 69.2, 21.6, 32.1),
}


def v1_cost(step: str) -> float:
    n, p, ca, o = V1_WEEK[step]
    return (p - ca) * 0.10 + ca * 0.01 + o * 0.50


def load(name: str) -> list[dict]:
    return [json.loads(l) for l in open(os.path.join(DATA, name), encoding="utf-8")]


def auc(scores, labels) -> float:
    pos = [s for s, y in zip(scores, labels) if y]
    neg = [s for s, y in zip(scores, labels) if not y]
    if not pos or not neg:
        return float("nan")
    return sum((p > n) + 0.5 * (p == n) for p in pos for n in neg) / (len(pos) * len(neg))


def prf(pred, labels) -> tuple[float, float, float]:
    tp = sum(p and y for p, y in zip(pred, labels))
    fp = sum(p and not y for p, y in zip(pred, labels))
    fn = sum(y and not p for p, y in zip(pred, labels))
    acc = sum(p == y for p, y in zip(pred, labels)) / max(len(labels), 1)
    return tp / max(tp + fp, 1), tp / max(tp + fn, 1), acc


def speed(us) -> str:
    ms = sorted(u.ms for u in us)
    return f"median {ms[len(ms) // 2] / 1000:.1f} s, p95 {ms[int(len(ms) * .95)] / 1000:.1f} s" if ms else "-"


def cost_line(step: str, us) -> str:
    n = V1_WEEK[step][0]
    cpu_h = n * statistics.median(u.ms for u in us) / 3.6e6 if us else 0
    return (f"Old pipeline: {n:,} paid calls a week, about ${v1_cost(step):.2f}. Open model: $0 per call; "
            f"about {cpu_h:.0f} CPU-hours a week at the speed measured here (one process on the dev machine; a dedicated server is faster).")


def save(name, rows):
    os.makedirs(ITEMS, exist_ok=True)
    with open(os.path.join(ITEMS, name), "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")


def at_most_mattered(scores, rows, allow) -> tuple[float, int, int]:
    """Lowest threshold that skips at most `allow` emails that mattered; returns (threshold, skips, old skips caught)."""
    best = None
    for t in sorted(set(scores), reverse=True):
        if sum(1 for s, r in zip(scores, rows) if r["mattered"] and s >= t) <= allow:
            best = t
        else:
            break
    if best is None:
        return 1.0, 0, 0
    sk = [s >= best for s in scores]
    return best, sum(sk), sum(1 for a, r in zip(sk, rows) if a and r["v1"] == "skipped")


def eval_keepskip(llm, n, out):
    rows = sorted(load("keepskip.jsonl"), key=lambda r: r["t"])
    cut = int(len(rows) * 0.75)
    train, test = rows[:cut], rows[cut:]
    base = S.KeepSkipBaseline().fit([r["x"] for r in train], [r["skip"] for r in train])
    sample = random.Random(7).sample(test, min(n, len(test)))
    pb = base.p_skip([r["x"] for r in sample])
    pl, us = [], []
    for r in sample:
        p, u = S.keep_skip_llm(llm, r["x"])
        pl.append(p)
        us.append(u)
    save("keepskip.jsonl", [{"id": r["id"], "p_base": b, "p_llm": l} for r, b, l in zip(sample, pb, pl)])
    nm, nv = sum(r["mattered"] for r in sample), sum(r["v1"] == "skipped" for r in sample)
    out += [f"## Keep / skip ({len(sample)} unseen emails the rules leave unclear; {nv} skipped by the old pipeline, "
            f"{nm} ended up on a linked load)", "",
            "| | AUC | skips at 0 mattered lost | old skips caught | skips at 2 mattered lost | old skips caught | speed |",
            "|---|---|---|---|---|---|---|"]
    y = [r["skip"] for r in sample]
    for name, sc, sp in (("TF-IDF, trained on 10k masked emails", pb, "about 1 ms"), ("open model, zero-shot", pl, speed(us)),
                         ("average of both", [(a + b) / 2 for a, b in zip(pb, pl)], "both")):
        _, s0, c0 = at_most_mattered(sc, sample, 0)
        _, s2, c2 = at_most_mattered(sc, sample, 2)
        out.append(f"| {name} | {auc(sc, y):.3f} | {s0} | {c0} of {nv} | {s2} | {c2} of {nv} | {sp} |")
    out += ["", cost_line("keepskip", us), ""]


def eval_binary(step, rows, label_key, base_fn, llm_fn, llm, title, out):
    pb = [base_fn(r) for r in rows]
    pl, us = [], []
    for r in rows:
        p, u = llm_fn(llm, r)
        pl.append(p)
        us.append(u)
    y = [bool(r[label_key]) for r in rows]
    save(f"{step}.jsonl", [{"id": r["id"], "p_base": b, "p_llm": l, "label": t} for r, b, l, t in zip(rows, pb, pl, y)])
    out += [f"## {title}", "", "| | AUC | precision | recall | accuracy | speed |", "|---|---|---|---|---|---|"]
    for name, sc, thr, sp in (("rules (no model)", pb, 0.75, "under 1 ms"), ("open model, zero-shot", pl, 0.5, speed(us))):
        p, r_, a = prf([s >= thr for s in sc], y)
        out.append(f"| {name} | {auc(sc, y):.3f} | {p:.0%} | {r_:.0%} | {a:.0%} | {sp} |")
    out += ["", cost_line(step, us), ""]


FACT = re.compile(r"\b\d{1,2}/\d{1,2}(?:/\d{2,4})?\b|\b\d{3,}\b|\$\s?\d[\d,.]*")


def facts(text: str) -> set[str]:
    return {f.replace(" ", "").lstrip("$") for f in FACT.findall(text or "")}


BS_NUMBERS = ("buysell_no", "pickup_no", "rel_no", "ref_po_no", "ref_so_no", "booking_no", "ref_equip_no", "total_weight_lbs")


def _num(v) -> str:
    v = str(v).strip()
    return v[:-2] if v.endswith(".0") else v


def eval_summary(llm, n, out):
    """Truth = the load's BuySell record (masked), not another model's summary."""
    rows = load("summary.jsonl")[:n]
    recalls, mat_hits, mat_n, cust_hits, cust_n, valid, us, saved, invented = [], 0, 0, 0, 0, 0, [], [], 0
    for r in rows:
        got, u = S.summary_llm(llm, r["emails"])
        us.append(u)
        valid += bool(got["active_summary"])
        bs = r.get("buysell") or {}
        mine = " ".join(got.values())
        src = " ".join(" ".join([e["subject"], e["body"]] + e.get("attachments", [])) for e in r["emails"])
        in_src = {f for f in (_num(bs[k]) for k in BS_NUMBERS if bs.get(k)) if f and f in src}
        if in_src:
            recalls.append(sum(f in mine for f in in_src) / len(in_src))      # record numbers the emails mention
        words = {w for w in (x.lower() for x in re.findall(r"[A-Za-z]{3,}", bs.get("grade_description", "")))
                 if w in src.lower()}
        if words:
            mat_n += 1
            mat_hits += any(w in mine.lower() for w in words)
        for ph in ("[CUSTOMER]", "[SUPPLIER]"):                                # BuySell parties the emails name
            if ph in src:
                cust_n += 1
                cust_hits += ph in mine
        invented += len(facts(mine) - facts(src))                         # numbers the model wrote that no email has
        saved.append({"id": r["id"], "summary": got, "ms": round(u.ms)})
    save("summary.jsonl", saved)
    pct = lambda a, b: f"{a} of {b} ({a / b:.0%})" if b else "-"
    out += [f"## Portal summaries ({len(rows)} loads an account manager linked; truth = the load's BuySell record)", "",
            "| | result |", "|---|---|",
            f"| valid JSON with an overall summary | {valid} of {len(rows)} |",
            f"| BuySell numbers (load, pickup, release, PO, SO, booking, equipment, weight) that the emails mention, "
            f"also in the summary | {statistics.mean(recalls):.0%} (over {len(recalls)} loads) |" if recalls
            else "| BuySell numbers | - |",
            f"| material from the BuySell record named in the summary | {pct(mat_hits, mat_n)} |",
            f"| customer / supplier from the BuySell record kept in the summary (when the emails name them) | "
            f"{pct(cust_hits, cust_n)} |",
            f"| numbers written that appear in no email (possible inventions) | {invented} in {len(rows)} summaries |",
            f"| speed | {speed(us)}; median {statistics.median(u.completion_tokens for u in us):.0f} output tokens |",
            "", cost_line("summary", us), ""]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--steps", nargs="+", default=["keepskip", "invoice", "intent", "summary"])
    ap.add_argument("--n", type=int, default=300)
    ap.add_argument("--summary-n", type=int, default=30)
    a = ap.parse_args()
    os.makedirs(RES, exist_ok=True)
    llm = LocalLLM()
    model = llm.model_name()
    out = [f"# Eval results: {model} on CPU, masked emails", "",
           f"Run {dt.datetime.now():%Y-%m-%d %H:%M}. Every number below is computed on masked text only.", ""]
    if "keepskip" in a.steps:
        eval_keepskip(llm, a.n, out)
    if "invoice" in a.steps:
        rows = random.Random(7).sample(load("invoice.jsonl"), min(a.n, 800))
        eval_binary("invoice", rows, "v1_invoice", S.invoice_rules, S.invoice_llm, llm,
                    f"Invoice or not ({len(rows)} emails with a billing hint; label = old pipeline's paid-model flag)", out)
    if "intent" in a.steps:
        rows = [dict(r, label=r["created_after"]) for r in load("intent.jsonl") if r["created_after"] == r["order_on_or_after"]]
        eval_binary("intent", rows, "label", S.intent_rules, S.intent_llm, llm,
                    f"New-load request or existing load ({len(rows)} no-number emails on linked loads)", out)
    if "summary" in a.steps:
        eval_summary(llm, a.summary_n, out)
    path = os.path.join(RES, f"latest-{re.sub(r'[^A-Za-z0-9.-]', '_', model)}.md")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(out) + "\n")
    print("\n".join(out))
    print(f"\n-> {path}")


if __name__ == "__main__":
    main()
