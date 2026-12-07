#!/usr/bin/env python3
"""Render each SteerCo page of a run as a one-pager: runs/<run>/steerco-<audience>.html.

Reads steerco-<audience>.md (the narrative), facts.json (written by engine/compute.py), checker.json and
approved.json when they exist. This script formats; every number on the page comes from those files. Each
citation becomes a small chip; hover it to see the source line or the computed fact behind it.

Usage
  python engine/render.py runs/run-01
"""
from __future__ import annotations

import argparse
import html
import json
import re
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "checker"))
from sources import ref_text, split_ref, squash  # noqa: E402
from check_narrative import check_page  # noqa: E402

CITE_RE = re.compile(r"\[([PSRMHTDK]):([^\]\s]+)\]")
STATUS = {"Green": "good", "Amber": "warning", "Red": "critical"}
CLASS_STATUS = {"Measured": "good", "Promised": "info", "Estimated": "warning"}
AUDIENCE_LABEL = {"internal": "For Orbitline leadership", "client": "For Larkspur's SteerCo"}
SIDE_FACTS = [
    ("status.overall", "Status (computed)"), ("status.last_reported", "Last reported"),
    ("schedule.data_needed_by", "Carrier data needed by"), ("schedule.slack_days", "Slack before UAT"),
    ("schedule.m3_forecast", "Carrier work done, at best"), ("decision.d1.decide_by", "Go-live decision by"),
    ("decision.d3.decide_by", "Interface decision by"), ("scope.asks_usd", "Unsigned extra work"),
    ("quality.reopen_last_pct", "Work reopened, latest week"), ("sponsor.steercos_attended", "Sponsor attendance"),
    ("delivery.burn_per_week_usd", "Team cost a week"),
]

CSS = """
:root{color-scheme:light;--page:#f6f6f4;--surface:#fff;--ink:#191919;--ink-2:#5f5f5f;--grid:#e6e6e3;
--border:rgba(11,11,11,.10);--accent:#257de0;--good:#0a8f2a;--warning:#c98a00;--critical:#c93232;--info:#3a6fd8}
@media (prefers-color-scheme:dark){:root{color-scheme:dark;--page:#0d0d0d;--surface:#181818;--ink:#efefef;
--ink-2:#a2a2a2;--grid:#2e2e2e;--border:rgba(255,255,255,.10);--accent:#4a95ef}}
*{box-sizing:border-box}
body{margin:0;background:var(--page);color:var(--ink);font:15px/1.55 system-ui,-apple-system,"Segoe UI",sans-serif}
main{max-width:1180px;margin:0 auto;padding:28px 20px 48px}
header{display:flex;flex-wrap:wrap;gap:12px 20px;align-items:flex-end;justify-content:space-between;margin-bottom:18px}
h1{font-size:26px;line-height:1.2;margin:0}
.sub{color:var(--ink-2);margin:4px 0 0}
.badges{display:flex;flex-wrap:wrap;gap:8px}
.chip{display:inline-flex;align-items:center;gap:6px;padding:3px 11px;border-radius:999px;font-size:13px;font-weight:600;
background:color-mix(in srgb,var(--st) 15%,var(--surface));color:var(--ink);border:1px solid color-mix(in srgb,var(--st) 35%,transparent)}
.chip i{width:9px;height:9px;border-radius:50%;background:var(--st);display:inline-block}
[data-st=good]{--st:var(--good)}[data-st=warning]{--st:var(--warning)}[data-st=critical]{--st:var(--critical)}[data-st=info]{--st:var(--info)}
.grid{display:grid;grid-template-columns:minmax(0,1fr) 300px;gap:18px;align-items:start}
.panel{background:var(--surface);border:1px solid var(--border);border-radius:12px;padding:18px 20px}
.headline{font-size:19px;line-height:1.45;font-weight:500}
section{margin-top:16px}
h2{font-size:13px;letter-spacing:.06em;text-transform:uppercase;color:var(--ink-2);margin:0 0 10px}
ol,ul{margin:0;padding-left:20px}
li{margin:0 0 10px}
.risks li{padding:2px 0}
.roi li{list-style:none;margin-left:-20px}
.cls{display:inline-block;min-width:82px;font-size:12px;font-weight:700;margin-right:6px;padding:1px 8px;border-radius:6px;
background:color-mix(in srgb,var(--st) 16%,var(--surface));color:var(--ink);text-align:center}
.decisions li{border-left:3px solid var(--accent);padding-left:12px;margin-left:-20px;list-style:none;margin-bottom:14px}
.cite{display:inline-block;font-size:10.5px;line-height:1.5;padding:0 6px;margin:0 1px;border-radius:999px;color:var(--ink-2);
background:color-mix(in srgb,var(--ink-2) 12%,var(--surface));white-space:nowrap;cursor:help;vertical-align:1px}
.cite.k{color:var(--accent);background:color-mix(in srgb,var(--accent) 12%,var(--surface))}
aside dl{margin:0}
aside div.row{padding:8px 0;border-top:1px solid var(--grid)}
aside div.row:first-child{border-top:0;padding-top:0}
aside dt{font-size:12px;color:var(--ink-2)}
aside dd{margin:2px 0 0;font-weight:600}
.note{font-size:12.5px;color:var(--ink-2)}
footer{margin-top:20px;font-size:12.5px;color:var(--ink-2)}
@media (max-width:900px){.grid{grid-template-columns:1fr}}
@page{size:A4;margin:8mm 9mm}
@media print{:root{color-scheme:light;--page:#fff;--surface:#fff;--ink:#191919;--ink-2:#5f5f5f;--grid:#e6e6e3;
--border:rgba(11,11,11,.16);--accent:#257de0}*{-webkit-print-color-adjust:exact;print-color-adjust:exact}
html{zoom:.95}body{background:#fff;font-size:10.5px;line-height:1.38}main{max-width:none;padding:0}
.grid{grid-template-columns:minmax(0,1fr) 190px !important;gap:10px}.panel{border-color:#ddd;padding:8px 11px;border-radius:8px}
h1{font-size:17px}.sub{font-size:10px}header{margin-bottom:8px}.chip{font-size:9.5px;padding:1px 7px}
.headline{font-size:12.5px}section{margin-top:7px}h2{font-size:9.5px;margin-bottom:5px}li{margin-bottom:4px}
.decisions li{margin-bottom:6px}.cite{font-size:7.5px;padding:0 4px}aside dd{font-size:10px}aside div.row{padding:4px 0}
.note,footer{font-size:9px}footer{margin-top:8px}}
"""


def esc(x) -> str:
    return html.escape(str(x), quote=True)


def long_date(iso: str) -> str:
    d = date.fromisoformat(iso)
    return f"{d.day} {d:%B %Y}"


def cite_title(kind: str, body: str, facts: dict) -> str:
    if kind == "K":
        f = facts.get(body)
        return f"{f['label']}: {f['display']}" if f else "unknown fact"
    text = ref_text(f"{kind}:{body}") or "does not resolve"
    text = squash(re.sub(r"^#+.*$", "", text, flags=re.M))
    return text[:300] + ("..." if len(text) > 300 else "")


def inline(text: str, facts: dict) -> str:
    """Escape, bold, and turn citations into chips with the source as a tooltip."""
    out, pos = [], 0
    for m in CITE_RE.finditer(text):
        out.append(esc(text[pos:m.start()]))
        kind, body = m.group(1), m.group(2)
        label = body if kind == "K" else (body.split("/")[-1] if "/" in body else body)
        out.append(f'<span class="cite{" k" if kind == "K" else ""}" title="{esc(cite_title(kind, body, facts))}">'
                   f'{esc(kind)}: {esc(label)}</span>')
        pos = m.end()
    out.append(esc(text[pos:]))
    s = "".join(out)
    return re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)


def sections(md: str) -> tuple[str, dict]:
    md = re.sub(r"<!--.*?-->", "", md, flags=re.S)
    title, out, cur = "", {}, None
    for line in md.splitlines():
        if line.startswith("# "):
            title = line[2:].strip()
        elif line.startswith("## "):
            cur = line[3:].strip()
            out[cur] = []
        elif cur and line.strip():
            out[cur].append(line.rstrip())
    return title, out


def list_html(lines: list[str], facts: dict, cls: str = "") -> str:
    items, ordered = [], False
    for ln in lines:
        m = re.match(r"^\s*(\d+[.)]|[-*+])\s+(.*)$", ln)
        if m:
            ordered = ordered or m.group(1)[0].isdigit()
            items.append(m.group(2))
        elif items:
            items[-1] += " " + ln.strip()
        else:
            items.append(ln.strip())
    lis = []
    for it in items:
        badge = ""
        if cls == "roi":
            ids = [b for k, b in CITE_RE.findall(it) if k == "K" and facts.get(b, {}).get("class")]
            if ids:
                c = facts[ids[0]]["class"]
                badge = f'<span class="cls" data-st="{CLASS_STATUS[c]}">{c}</span>'
                it = re.sub(r"^(Measured|Promised|Estimated?|Estimate)\s*:\s*", "", it, flags=re.I)
        lis.append(f"<li>{badge}{inline(it, facts)}</li>")
    tag = "ol" if ordered else "ul"
    return f'<{tag} class="{cls}">' + "".join(lis) + f"</{tag}>"


def render(run: Path, audience: str, facts_doc: dict) -> Path:
    facts = facts_doc["facts"]
    md = (run / f"steerco-{audience}.md").read_text(encoding="utf-8")
    title, secs = sections(md)
    result = check_page(run / f"steerco-{audience}.md", audience, facts_doc)
    rounds = []
    if (run / "checker.json").exists():
        for p in json.loads((run / "checker.json").read_text(encoding="utf-8")).get("pages", []):
            if p["audience"] == audience:
                rounds = p.get("rounds") or []
    approved = {}
    if (run / "approved.json").exists():
        approved = json.loads((run / "approved.json").read_text(encoding="utf-8")).get(audience, {})
    status = facts.get("status.overall", {}).get("value", "Unknown")
    reported = facts.get("status.last_reported", {}).get("value")

    badges = [f'<span class="chip" data-st="{STATUS.get(status, "info")}"><i></i>Status: {esc(status)} (computed)</span>']
    if reported and reported != status:
        badges.append(f'<span class="chip" data-st="{STATUS.get(reported, "info")}"><i></i>Last reported: {esc(reported)}</span>')
    chk = "passed" if result["passed"] else f"{len(result['problems'])} problem(s)"
    badges.append(f'<span class="chip" data-st="{"good" if result["passed"] else "critical"}"><i></i>Checker: {chk}'
                  + (f" after {len(rounds)} check(s)" if rounds else "") + "</span>")
    if approved and result["passed"]:
        badges.append(f'<span class="chip" data-st="good"><i></i>Approved by {esc(approved["by"])}, {esc(approved["at"])}</span>')
    else:
        badges.append('<span class="chip" data-st="warning"><i></i>Draft: not approved</span>')

    body = []
    order = [("Headline", ""), ("Risks that need you", "risks"), ("Decisions needed", "decisions"), ("ROI so far", "roi"),
             ("Also watching", ""), ("What we are doing", "")]
    for name, cls in order:
        lines = next((v for k, v in secs.items() if k.lower().startswith(name.lower())), [])
        if not lines:
            continue
        if name == "Headline":
            body.append(f'<div class="panel headline">{inline(" ".join(lines), facts)}</div>')
            continue
        body.append(f'<section class="panel"><h2>{esc(name)}</h2>{list_html(lines, facts, cls)}</section>')

    side = []
    for fid, label in SIDE_FACTS:
        f = facts.get(fid)
        if not f or (audience == "client" and fid.startswith("delivery.")):
            continue
        side.append(f'<div class="row"><dt>{esc(label)}</dt><dd>{esc(f["display"])}</dd></div>')
    reasons = facts.get("status.overall", {}).get("label", "")
    page = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(title or "SteerCo page")}</title><style>{CSS}</style></head>
<body><main>
<header><div><h1>{esc(title)}</h1><p class="sub">{esc(AUDIENCE_LABEL.get(audience, audience))} · SteerCo {esc(long_date(facts_doc["steerco"]))} · written {esc(long_date(facts_doc["today"]))}</p></div>
<div class="badges">{"".join(badges)}</div></header>
<div class="grid"><div>{"".join(body)}</div>
<aside class="panel"><h2>Facts behind this page</h2><dl>{"".join(side)}</dl>
<p class="note">{esc(reasons)}.</p>
<p class="note">Every number on the page cites a source line or a fact the code computed. Hover a chip to see it.</p></aside></div>
<footer>YardFlow, Orbitline Software and Larkspur Logistics are made up; every person and number is synthetic.
Narrative: {esc(f"steerco-{audience}.md")} · facts: facts.json · checks: checker/check_narrative.py ({result["words"]} words).</footer>
</main></body></html>
"""
    out = run / f"steerco-{audience}.html"
    out.write_text(page, encoding="utf-8")
    return out


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("run")
    ap.add_argument("--audience", choices=("internal", "client"), action="append")
    args = ap.parse_args()
    run = Path(args.run)
    facts_doc = json.loads((run / "facts.json").read_text(encoding="utf-8"))
    done = 0
    for audience in args.audience or ("internal", "client"):
        if (run / f"steerco-{audience}.md").exists():
            print(f"Wrote {render(run, audience, facts_doc)}")
            done += 1
    if not done:
        print(f"No steerco-<audience>.md in {run}")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
