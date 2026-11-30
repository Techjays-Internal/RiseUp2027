"""Renders the pipeline result as HTML (for presenting), Markdown (for handoff) and JSON."""
from __future__ import annotations

import html
import json
from datetime import datetime
from pathlib import Path

ORDER = ["conflict", "unsupported", "unverified", "ambiguous", "covered"]
COLOURS = {
    "covered": "#1f7a4d", "ambiguous": "#b7791f", "unsupported": "#c53030",
    "conflict": "#9b2c2c", "unverified": "#5a67d8",
}
LABELS = {
    "covered": "Covered", "ambiguous": "Ambiguous", "unsupported": "Not supported",
    "conflict": "Conflicts with policy", "unverified": "Not in reality base",
}


def _e(value) -> str:
    return html.escape("" if value is None else str(value))


def _sorted(rows: list[dict]) -> list[dict]:
    return sorted(rows, key=lambda r: (ORDER.index(r["status"]) if r["status"] in ORDER else 9, r["id"]))


def write_json(result: dict, out: Path) -> None:
    out.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")


def write_markdown(result: dict, out: Path) -> None:
    t = result["totals"]
    lines = [
        "# Pre-sales to delivery handoff: gap report",
        "",
        f"- Documents reviewed: {', '.join(result['documents'])}",
        f"- Engine: {result['engine']}" + (f" ({result['model']})" if result.get("model") else ""),
        f"- Reality base version: {result.get('reality_version')}",
        f"- Commitments found: **{t['commitments']}**, high risk: **{t['high_risk']}**, "
        f"needs review: **{t['needs_review']}**, handoff readiness: **{result['readiness_pct']}%**",
        "",
        "## Questions delivery must answer before kickoff",
        "",
    ]
    lines += [f"- {q}" for q in result["questions"]] or ["- None"]
    lines += ["", "## Commitments", "",
              "| ID | Status | Commitment | Reality ref | Rationale | Safer SOW wording |",
              "|---|---|---|---|---|---|"]
    for r in _sorted(result["commitments"]):
        cells = [r["id"], LABELS.get(r["status"], r["status"]), r["text"], r.get("reality_ref") or "—",
                 r.get("rationale") or "", r.get("safer_wording") or "—"]
        lines.append("| " + " | ".join(str(c).replace("|", "/").replace("\n", " ") for c in cells) + " |")
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_html(result: dict, out: Path, categories: dict) -> None:
    t = result["totals"]
    cat_label = {c["id"]: c["label"] for c in categories["categories"]}
    counts = result["counts"]
    total = max(t["commitments"], 1)

    bar = "".join(
        f'<div class="seg" style="width:{100 * counts.get(s, 0) / total:.1f}%;background:{COLOURS[s]}" '
        f'title="{LABELS[s]}: {counts.get(s, 0)}"></div>'
        for s in ORDER if counts.get(s, 0)
    )
    legend = "".join(
        f'<span class="chip"><i style="background:{COLOURS[s]}"></i>{LABELS[s]} <b>{counts.get(s, 0)}</b></span>'
        for s in ORDER
    )
    cards = [
        ("Commitments found", t["commitments"], ""),
        ("High risk", t["high_risk"], "risk"),
        ("Needs review", t["needs_review"], "warn"),
        ("Handoff readiness", f"{result['readiness_pct']}%", "good"),
    ]
    card_html = "".join(
        f'<div class="card {cls}"><span>{_e(label)}</span><strong>{_e(val)}</strong></div>'
        for label, val, cls in cards
    )

    rows_html = []
    for r in _sorted(result["commitments"]):
        colour = COLOURS.get(r["status"], "#555")
        quote = f'<div class="quote">“{_e(r["source_quote"])}”</div>' if r.get("source_quote") else ""
        sow_tag = '<span class="tag">In SOW</span>' if r.get("in_sow") else '<span class="tag warn-tag">Verbal only</span>'
        rows_html.append(f"""
        <tr>
          <td><span class="status" style="background:{colour}">{_e(LABELS.get(r['status'], r['status']))}</span></td>
          <td><div class="ctext">{_e(r['text'])}</div>{quote}
              <div class="meta">{_e(r['id'])} · {_e(cat_label.get(r['category'], r['category']))} · {_e(r['source_doc'])} · {sow_tag}</div></td>
          <td>{_e(r.get('rationale') or '')}<div class="meta">Ref: {_e(r.get('reality_ref') or '—')}</div></td>
          <td>{_e(r.get('safer_wording') or '—')}</td>
        </tr>""")

    questions = "".join(f"<li>{_e(q)}</li>" for q in result["questions"]) or "<li>None</li>"
    engine_line = f"Engine: {_e(result['engine'])}" + (f" · model {_e(result['model'])}" if result.get("model") else "")
    generated = datetime.now().strftime("%d %b %Y, %H:%M")

    doc = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Handoff Gap Report</title>
<style>
:root {{ --bg:#f7f8fa; --card:#fff; --ink:#1a202c; --muted:#64748b; --line:#e2e8f0; }}
@media (prefers-color-scheme: dark) {{ :root:not([data-theme="light"]) {{ --bg:#0f1419; --card:#18202a; --ink:#e6edf3; --muted:#8b98a8; --line:#2b3644; }} }}
:root[data-theme="dark"] {{ --bg:#0f1419; --card:#18202a; --ink:#e6edf3; --muted:#8b98a8; --line:#2b3644; }}
body {{ margin:0; background:var(--bg); color:var(--ink); font:15px/1.5 system-ui,-apple-system,Segoe UI,Roboto,sans-serif; }}
main {{ max-width:1100px; margin:0 auto; padding:32px 16px 64px; }}
h1 {{ margin:0 0 4px; font-size:26px; }} .sub {{ color:var(--muted); margin-bottom:24px; }}
.cards {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(170px,1fr)); gap:12px; margin-bottom:20px; }}
.card {{ background:var(--card); border:1px solid var(--line); border-radius:12px; padding:16px; }}
.card span {{ display:block; color:var(--muted); font-size:13px; }} .card strong {{ font-size:30px; }}
.card.risk strong {{ color:#c53030; }} .card.warn strong {{ color:#b7791f; }} .card.good strong {{ color:#1f7a4d; }}
.panel {{ background:var(--card); border:1px solid var(--line); border-radius:12px; padding:18px; margin-bottom:20px; }}
.panel h2 {{ margin:0 0 12px; font-size:17px; }}
.bar {{ display:flex; height:14px; border-radius:7px; overflow:hidden; background:var(--line); }}
.seg {{ height:100%; }} .legend {{ margin-top:12px; display:flex; flex-wrap:wrap; gap:14px; }}
.chip {{ font-size:13px; color:var(--muted); }} .chip i {{ display:inline-block; width:10px; height:10px; border-radius:2px; margin-right:6px; }}
ol, ul {{ margin:0; padding-left:20px; }} li {{ margin:6px 0; }}
table {{ width:100%; border-collapse:collapse; background:var(--card); border:1px solid var(--line); border-radius:12px; overflow:hidden; }}
th, td {{ text-align:left; vertical-align:top; padding:12px; border-bottom:1px solid var(--line); }}
th {{ font-size:12px; text-transform:uppercase; letter-spacing:.05em; color:var(--muted); }}
.status {{ color:#fff; font-size:12px; font-weight:600; padding:3px 9px; border-radius:999px; white-space:nowrap; }}
.ctext {{ font-weight:600; }} .quote {{ color:var(--muted); font-style:italic; margin-top:4px; font-size:13px; }}
.meta {{ color:var(--muted); font-size:12px; margin-top:6px; }}
.tag {{ background:#e6f4ec; color:#1f7a4d; padding:1px 6px; border-radius:4px; }}
.warn-tag {{ background:#fdf3e1; color:#8a5a00; }}
footer {{ color:var(--muted); font-size:12px; margin-top:24px; }}
@media (max-width:720px) {{
  table, thead, tbody, tr, td {{ display:block; width:100%; box-sizing:border-box; }}
  thead {{ display:none; }}
  tr {{ border-bottom:1px solid var(--line); padding:10px 4px; }}
  td {{ border:0; padding:4px 10px; }}
  td:first-child {{ padding-bottom:6px; }}
}}
</style></head>
<body><main>
<h1>Pre-sales to delivery handoff: gap report</h1>
<div class="sub">Documents: {_e(', '.join(result['documents']))} · Reality base {_e(result.get('reality_version'))} · {engine_line}</div>
<div class="cards">{card_html}</div>
<section class="panel"><h2>Where the commitments stand</h2>
  <div class="bar">{bar}</div><div class="legend">{legend}</div></section>
<section class="panel"><h2>Ask delivery before kickoff</h2><ol>{questions}</ol></section>
<section class="panel" style="padding:0;background:transparent;border:0"><table>
  <thead><tr><th style="width:150px">Status</th><th>Commitment &amp; source</th><th>Why</th><th>Safer SOW wording</th></tr></thead>
  <tbody>{''.join(rows_html)}</tbody></table></section>
<footer>Generated {generated}. Draft for internal review; verify every item against the actual SOW before sharing.</footer>
</main></body></html>"""
    out.write_text(doc, encoding="utf-8")
