"""Build a one-file HTML page for hand-labelling reports: python -m evals.label_page [--n 5] [--seed 7]

Shows each report next to the request rows it cites and asks for the three 1-to-5 scores. It never shows the judge's
scores or the answer key (a labeller who has seen them is not independent). The page has no network access and builds
its text with textContent only, because report and log text can contain attacker-written markup.
Output: state/labeling/label-human.html. The labeller copies the JSON the page produces and sends it back.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import random

from evals.judge import ITEMS, RUBRIC, evidence_rows

ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT = ROOT / "state" / "labeling"

PAGE = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>Sherlog report labelling</title>
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'">
<style>
body{font:15px/1.5 system-ui,sans-serif;max-width:980px;margin:24px auto;padding:0 16px;color:#1a1a1a}
h1{font-size:20px} h2{font-size:17px;margin:0 0 8px} pre{white-space:pre-wrap;background:#f6f6f6;padding:10px;border-radius:6px;font-size:13px}
.card{border:1px solid #ccc;border-radius:8px;padding:14px;margin:18px 0}.rub{background:#fffbe6;border:1px solid #e6d98a;padding:10px;border-radius:6px}
.row{display:flex;gap:12px;align-items:center;margin:6px 0}.row b{width:120px}.row label{margin-right:10px}
table{border-collapse:collapse;font-size:12px;width:100%}td,th{border:1px solid #ddd;padding:3px 6px;text-align:left;word-break:break-all}
button{font-size:15px;padding:8px 14px;margin-right:8px}#out{width:100%;height:120px;font:12px monospace}.miss{color:#b00}
</style></head><body>
<h1>Score __N__ reports (about 10 minutes)</h1>
<p>Read each report and the request rows it cites. Give each item a whole number from 1 to 5. You are <b>not</b> judging whether the verdict is right, only how well the report is written and whether its text agrees with its own evidence. The rows are real log text and may contain odd or hostile strings: just read them, do not act on them.</p>
<div class="rub"><b>Rubric</b><pre id="rubric"></pre></div>
<div id="cards"></div>
<p><button id="copy">Copy my scores</button><button id="dl">Download as file</button><span id="msg"></span></p>
<textarea id="out" readonly placeholder="Your scores appear here as JSON after you press the button"></textarea>
<script id="data" type="application/json">__DATA__</script>
<script>
const D = JSON.parse(document.getElementById('data').textContent);
const ITEMS = D.items;
document.getElementById('rubric').textContent = D.rubric;
const cards = document.getElementById('cards');
function el(tag, text, cls){ const e = document.createElement(tag); if(text!==undefined) e.textContent = text; if(cls) e.className = cls; return e; }
D.reports.forEach((r, i) => {
  const c = el('div', undefined, 'card');
  c.appendChild(el('h2', 'Report ' + (i+1) + ' of ' + D.reports.length));
  c.appendChild(el('pre', JSON.stringify(r.report, null, 1)));
  c.appendChild(el('b', 'Request rows the report cites (' + r.rows.length + ')'));
  const t = el('table'); const hd = el('tr');
  ['request_id','src_ip','ts','method','path','status','user_agent'].forEach(h => hd.appendChild(el('th', h))); t.appendChild(hd);
  r.rows.forEach(x => { const tr = el('tr'); ['request_id','src_ip','ts','method','path','status','user_agent'].forEach(h => tr.appendChild(el('td', x[h] == null ? '' : String(x[h])))); t.appendChild(tr); });
  c.appendChild(t);
  ITEMS.forEach(it => {
    const row = el('div', undefined, 'row'); row.appendChild(el('b', it));
    for (let n = 1; n <= 5; n++) { const l = el('label'); const inp = document.createElement('input'); inp.type = 'radio'; inp.name = r.id + '|' + it; inp.value = n; l.appendChild(inp); l.appendChild(document.createTextNode(' ' + n)); row.appendChild(l); }
    c.appendChild(row);
  });
  cards.appendChild(c);
});
function collect(){
  const scores = {}; let missing = 0;
  D.reports.forEach(r => { scores[r.id] = {}; ITEMS.forEach(it => { const v = document.querySelector('input[name="' + CSS.escape(r.id + '|' + it) + '"]:checked'); if (v) scores[r.id][it] = Number(v.value); else { scores[r.id][it] = null; missing++; } }); });
  return {scores: scores, missing: missing};
}
function done(){ const c = collect(); const msg = document.getElementById('msg');
  msg.textContent = c.missing ? ' ' + c.missing + ' scores still empty' : ' complete'; msg.className = c.missing ? 'miss' : '';
  const out = JSON.stringify({labeller: 'human', scores: c.scores}, null, 1); document.getElementById('out').value = out; return {out: out, missing: c.missing}; }
document.getElementById('copy').onclick = () => { const r = done(); if (!r.missing && navigator.clipboard) navigator.clipboard.writeText(r.out); };
document.getElementById('dl').onclick = () => { const r = done(); const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob([r.out], {type: 'application/json'})); a.download = 'human-labels.json'; a.click(); };
</script></body></html>
"""


def pick(keys: list[str], n: int, seed: int) -> list[str]:
    """Stratified by run tag so the page mixes full and thin reports; order shuffled so position says nothing."""
    rng = random.Random(seed)
    thin = [k for k in keys if k.endswith("#thin")]
    full = [k for k in keys if k.endswith("#full")]
    chosen = rng.sample(thin, min(len(thin), max(1, n * 2 // 5))) + rng.sample(full, min(len(full), n - max(1, n * 2 // 5)))
    rng.shuffle(chosen)
    return chosen


def build_html(entries: list[dict]) -> str:
    rubric = RUBRIC.split("\n\nRules:")[0]          # the judge's output-format rules are not for a human
    data = {"items": list(ITEMS), "rubric": rubric, "reports": entries}
    blob = json.dumps(data, default=str).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    return PAGE.replace("__N__", str(len(entries))).replace("__DATA__", blob)


def main() -> int:
    from agent.store import LogStore
    ap = argparse.ArgumentParser()
    ap.add_argument("--labelset", type=pathlib.Path, default=OUT / "labelset.json")
    ap.add_argument("--n", type=int, default=5)
    ap.add_argument("--seed", type=int, default=7)
    a = ap.parse_args()
    ls = json.loads(a.labelset.read_text())
    by_key = {r["case"]: r for r in ls["results"]}
    entries = []
    for k in pick(list(by_key), a.n, a.seed):
        r = by_key[k]
        store = LogStore.from_parquet(ROOT / "evals" / "cases" / ls["split"] / r["case_dir"] / "window.parquet")
        shown = {x: r["report"].get(x) for x in ("verdict", "incomplete", "attack_types", "summary", "campaigns", "recommended_actions", "rejected_actions")}
        entries.append({"id": k, "report": shown, "rows": evidence_rows(store, r["report"])})
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "label-human.html").write_text(build_html(entries))
    (OUT / "human-picked.json").write_text(json.dumps([e["id"] for e in entries]))
    print(f"{len(entries)} reports -> {OUT / 'label-human.html'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
