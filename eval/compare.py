"""Before/after table from results/eval/scores-v1.csv and scores-v2.csv -> results/eval/BEFORE_AFTER.md"""
import csv, json, pathlib, sys
sys.stdout.reconfigure(encoding="utf-8")

E = pathlib.Path(__file__).resolve().parents[1] / "results" / "eval"
rows = {v: {r["incident"]: r for r in csv.DictReader(open(E / f"scores-{v}.csv", encoding="utf-8"))} for v in ("v1", "v2")}
summ = {v: json.loads((E / f"summary-{v}.json").read_text(encoding="utf-8")) for v in ("v1", "v2")}
n = summ["v1"]["incidents"]
L = ["# Before and after: one change to the triage prompt", "",
     "v1 is the baseline prompt; v2 adds one block (DECISIONS.md D72). Same model, tools, incidents and scorer.", "",
     "| Measure | v1 | v2 |", "|---|---|---|"]
for k, label in [("top1", "Right root cause, first hypothesis (strict labels)"), ("top1_lenient", "Right root cause, first hypothesis (accepting the originating change, D73)"), ("top3", "Right root cause in top 3"),
                 ("runbook_ok", "Right runbook (or escalate)"), ("grounded", "All cited evidence real and seen")]:
    L.append(f"| {label} | {summ['v1'][k]}/{n} | {summ['v2'][k]}/{n} |")
for k, label in [("mean_conf_when_right", "Mean confidence when right"), ("mean_conf_when_wrong", "Mean confidence when wrong"),
                 ("tool_calls_mean", "Tool calls per incident")]:
    L.append(f"| {label} | {summ['v1'][k]} | {summ['v2'][k]} |")
for d in ("easy", "medium", "hard"):
    L.append(f"| Right first hypothesis, {d} | {summ['v1']['by_difficulty'][d]} | {summ['v2']['by_difficulty'][d]} |")
L += ["", "## Per incident", "", "| Incident | Difficulty | True cause | v1 first hypothesis | v2 first hypothesis | v1 runbook | v2 runbook |", "|---|---|---|---|---|---|---|"]
mark = lambda r: "✅" if r["top1"] == "1" else "❌"
rmark = lambda r: "✅" if r["runbook_ok"] == "1" else "❌"
for inc in sorted(rows["v1"]):
    a, b = rows["v1"][inc], rows["v2"].get(inc)
    L.append(f"| {inc} | {a['difficulty']} | `{a['truth']}` | {mark(a)} `{a['predicted']}` ({a['confidence']}) | "
             + (f"{mark(b)} `{b['predicted']}` ({b['confidence']})" if b else "—") + f" | {rmark(a)} `{a['runbook']}` | " + (f"{rmark(b)} `{b['runbook']}`" if b else "—") + " |")
old = (E / "BEFORE_AFTER.md").read_text(encoding="utf-8") if (E / "BEFORE_AFTER.md").exists() else ""
keep = old[old.index("\n## What the table says"):] if "\n## What the table says" in old else ""
(E / "BEFORE_AFTER.md").write_text("\n".join(L) + "\n" + keep, encoding="utf-8", newline="\n")
print("\n".join(L))
