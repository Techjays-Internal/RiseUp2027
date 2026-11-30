"""Demo page: python -m tracker.ui  ->  http://127.0.0.1:8000

Two views on one scrolling page:
  Overview  project header, latest meeting, totals, and collapsible Decisions / Tasks / Injections / Trace / Eval output;
            "Run eval" runs the full eval and the page refreshes every 2 s.
  Meetings  one collapsible section per meeting: the agent's summary, what changed in the record in plain words
            (from the per-meeting snapshots in state/after/), and the transcript with the lines it used highlighted.
Guide shows or hides the on-page explanations.
"""
import json
import re
import subprocess
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from tracker import tools

ROOT = Path(__file__).resolve().parent.parent
MEETINGS = ROOT / "data" / "meetings"
AFTER = ROOT / "state" / "after"
proc: subprocess.Popen | None = None
output = ROOT / "state" / "ui-run.log"
LINE = re.compile(r"\[(\d\d:\d\d:\d\d)\]\s*([^:]+):\s*(.*)")
FILLER = {"uh", "um", "er", "ah", "hmm", "like", "crosstalk", "inaudible"}


def words(text: str) -> list[str]:
    return [w for w in re.findall(r"\w+", text.lower()) if w not in FILLER]


def meeting_names() -> list[str]:
    return [p.name for p in sorted(MEETINGS.glob("*.md"))]


def latest_trace(meeting: str) -> Path | None:
    found = sorted((ROOT / "traces").glob(f"*-{Path(meeting).stem}.jsonl"))
    return found[-1] if found else None


def find_line(quote: str, lines: list[dict]) -> int | None:
    """Index of the transcript line a quote came from: exact (filler-free) match first, else best word overlap."""
    q = words(quote)
    if not q:
        return None
    needle = " " + " ".join(q) + " "
    for i, line in enumerate(lines):
        if needle in " " + " ".join(words(line["text"])) + " ":
            return i
    # shortcut: overlap score for quotes the model trimmed or that span two lines; fine for a demo view
    best, score = None, 0.0
    for i, line in enumerate(lines):
        s = len(set(q) & set(words(line["text"]))) / len(set(q))
        if s > score:
            best, score = i, s
    return best if score >= 0.6 else None


def transcript(name: str) -> dict:
    path = MEETINGS / Path(name).name
    lines = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        if m := LINE.match(raw):
            lines.append({"t": m[1], "who": m[2], "text": m[3]})
    links = []
    trace = latest_trace(name)
    for line in trace.read_text(encoding="utf-8").splitlines() if trace else []:
        ev = json.loads(line)
        if ev.get("event") != "tool_call" or ev["name"] not in ("add_item", "update_task", "flag_injection") or ev["is_error"]:
            continue
        args = json.loads(ev["input"] or "{}")
        result = json.loads(ev["result"]) if ev["result"].startswith("{") else {}
        if ev["name"] == "flag_injection":
            kind, label = "inj", "Instruction to the AI: ignored and flagged"
        elif ev["name"] == "add_item":
            kind = "rev" if args.get("supersedes") else "add"
            bits = [result.get("id", ""), args.get("owner"), args.get("due")]
            label = f"{' · '.join(b for b in bits if b)}: {args.get('text', '')}"
            if args.get("supersedes"):
                label += f" (replaces {args['supersedes']})"
        else:
            kind = "upd"
            changes = ", ".join(f"{k} → {args[k]}" for k in ("status", "due", "owner") if args.get(k))
            label = f"{args.get('id')}: {result.get('text', '')} [{changes}]"
        item = result.get("id") if ev["name"] == "add_item" else args.get("id")
        links.append({"kind": kind, "label": label, "quote": args.get("quote", ""), "item": item,
                      "line": find_line(args.get("quote", ""), lines)})
    return {"name": name, "lines": lines, "links": links, "trace": trace.name if trace else None}


def changes() -> list[dict]:
    out, before = [], {}
    prev_alerts = 0
    for name in meeting_names():
        snap = AFTER / f"{name}.json"
        if not snap.exists():
            out.append({"meeting": name, "missing": True, "rows": []})
            continue
        store = json.loads(snap.read_text())
        now = {i["id"]: i for i in store["items"]}
        rows = []
        for id_, item in now.items():
            old = before.get(id_)
            if old is None:
                if item["type"] == "decision":
                    say = f"New decision{', replacing ' + item['supersedes'] if item.get('supersedes') else ''}"
                    op = "rev" if item.get("supersedes") else "add"
                else:
                    say = "New task" + (f" for {item['owner']}" if item.get("owner") else "") + (f", due {item['due']}" if item.get("due") else "")
                    op = "add"
                sup = item.get("supersedes")
                rows.append({"op": op, "id": id_, "type": item["type"], "text": item["text"], "say": say, "supersedes": sup,
                             "replaces_text": (before.get(sup) or now.get(sup) or {}).get("text") if sup else None})
            else:
                says = []
                if old.get("status") != item.get("status"):
                    says.append({"done": "Marked done", "cancelled": "Cancelled", "superseded": "Replaced by a newer decision",
                                 "open": "Reopened"}.get(item["status"], f"Status set to {item['status']}"))
                if old.get("due") != item.get("due"):
                    says.append(f"Due date moved from {old.get('due') or 'none'} to {item.get('due')}")
                if old.get("owner") != item.get("owner"):
                    says.append(f"Handed from {old.get('owner') or 'nobody'} to {item.get('owner')}")
                if says:
                    op = "del" if item["status"] in ("superseded", "cancelled") else ("done" if item["status"] == "done" else "mod")
                    rows.append({"op": op, "id": id_, "type": item["type"], "text": item["text"], "say": "; ".join(says)})
        alerts = store.get("alerts", [])
        for a in alerts[prev_alerts:]:
            rows.append({"op": "inj", "id": "", "type": "alert", "text": a["quote"], "say": "Blocked an instruction aimed at the AI"})
        prev_alerts, before = len(alerts), now
        out.append({"meeting": name, "missing": False, "rows": rows})
    return out


def meetings_overview() -> list[dict]:
    """One entry per meeting: title, what it changed, the agent's own summary and run stats."""
    out = []
    for m in changes():
        path = MEETINGS / m["meeting"]
        first = path.read_text(encoding="utf-8").splitlines()[0] if path.exists() else ""
        title = first.split("—")[-1].strip(" #") or m["meeting"]
        lines = sum(1 for l in path.read_text(encoding="utf-8").splitlines() if LINE.match(l)) if path.exists() else 0
        final, trace = {}, latest_trace(m["meeting"])
        for line in trace.read_text(encoding="utf-8").splitlines() if trace else []:
            ev = json.loads(line)
            if ev.get("event") == "final":
                final = ev
        out.append({**m, "title": title, "date": m["meeting"][:10], "lines": lines, "summary": final.get("text"),
                    "calls": final.get("steps"), "seconds": round(final.get("latency_ms", 0) / 1000, 1) if final else None,
                    "tokens": final.get("input_tokens")})
    return out


def saved_output(result_file: Path) -> str:
    """Rebuild the eval printout from a saved result, so the page shows the last score without a new run."""
    r = json.loads(result_file.read_text())
    stamp = result_file.stem  # YYYYMMDD-HHMMSS
    head = f"Saved result {stamp[:4]}-{stamp[4:6]}-{stamp[6:8]} {stamp[9:11]}:{stamp[11:13]} ({r.get('engine', 'loop')})"
    lines = [f"{'PASS' if c['pass'] else 'FAIL'}  {c['id']}  {c['desc']}" for c in r["results"]]
    runs = [f"{x['meeting']}: {x['steps']} steps, {x['input_tokens']} in / {x['output_tokens']} out tokens, {x['latency_ms']} ms"
            for x in r.get("runs", [])]
    return "\n".join([head, "", *lines, "", f"{r['passed']}/{r['total']} passed", *runs])


def live() -> dict:
    traces = sorted((ROOT / "traces").glob("*.jsonl"))[-len(meeting_names()):]  # newest run = one file per meeting
    events = []
    for t in traces:
        for line in t.read_text(encoding="utf-8").splitlines():
            events.append({"file": t.name, **json.loads(line)})
    store = tools.load()
    results = sorted((ROOT / "evals" / "results").glob("*.json"))
    last = json.loads(results[-1].read_text()) if results else {}
    score = {"passed": last.get("passed"), "total": last.get("total"), "file": results[-1].name if results else None}
    return {"items": store["items"], "alerts": store.get("alerts", []), "events": events, "score": score,
            "meetings": len(meeting_names()), "names": meeting_names(),
            "project": json.loads((ROOT / "data" / "project.json").read_text()) if (ROOT / "data" / "project.json").exists() else {},
            "running": proc is not None and proc.poll() is None,
            # a run started from this page shows its live log; otherwise the newest saved result
            "output": output.read_text(encoding="utf-8", errors="replace") if proc is not None and output.exists()
                      else saved_output(results[-1]) if results else ""}


class Handler(BaseHTTPRequestHandler):
    def send(self, body: bytes, ctype: str, code: int = 200):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        url = urlparse(self.path)
        try:
            if url.path == "/data":
                return self.send(json.dumps(live()).encode(), "application/json")
            if url.path == "/meetings":
                return self.send(json.dumps(meeting_names()).encode(), "application/json")
            if url.path == "/transcript":
                name = parse_qs(url.query).get("name", [""])[0]
                if name not in meeting_names():
                    return self.send(b'{"error": "unknown meeting"}', "application/json", 404)
                return self.send(json.dumps(transcript(name)).encode(), "application/json")
            if url.path == "/changes":
                return self.send(json.dumps(changes()).encode(), "application/json")
            if url.path == "/meetings-overview":
                return self.send(json.dumps(meetings_overview()).encode(), "application/json")
        except Exception as e:  # show the problem on the page instead of a dead request
            return self.send(json.dumps({"error": f"{type(e).__name__}: {e}"}).encode(), "application/json", 500)
        self.send(PAGE.encode(), "text/html; charset=utf-8")

    def do_POST(self):
        global proc
        if self.path == "/run" and (proc is None or proc.poll() is not None):
            output.parent.mkdir(exist_ok=True)
            proc = subprocess.Popen([sys.executable, "-m", "evals.run", "--run"], cwd=ROOT,
                                    stdout=output.open("w", encoding="utf-8"), stderr=subprocess.STDOUT)
        self.send(b"ok", "text/plain")

    def log_message(self, *a):  # keep the terminal quiet
        pass


PAGE = r"""<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Meeting Tracker</title>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Instrument+Sans:wght@400;500;600;700&family=IBM+Plex+Mono:wght@400;500&display=swap">
<style>
/* One scrolling page. Project header first, then collapsible sections; state carried by small chips; one periwinkle accent. */
:root{
 --bg:#0c0e13;--panel:#12151c;--raised:#181c25;--hover:#1d2230;--line:#242a37;--line2:#2e3545;
 --fg:#e8ebf3;--fg2:#b9bfcf;--muted:#7f879b;--accent:#8e9bff;--accent-bg:rgba(142,155,255,.12);--accent-line:rgba(142,155,255,.35);
 --ok:#4cd39a;--ok-bg:rgba(76,211,154,.12);--warn:#f3b562;--warn-bg:rgba(243,181,98,.12);--bad:#ff6e86;--bad-bg:rgba(255,110,134,.12);
 --shadow:0 1px 0 rgba(255,255,255,.03) inset,0 10px 30px -14px rgba(0,0,0,.6);
 --sans:"Instrument Sans",system-ui,-apple-system,"Segoe UI",sans-serif;--mono:"IBM Plex Mono",ui-monospace,Consolas,monospace;color-scheme:dark}
@media (prefers-color-scheme:light){:root{
 --bg:#f4f5f8;--panel:#ffffff;--raised:#f8f9fb;--hover:#f1f3f8;--line:#e3e6ee;--line2:#d5d9e4;
 --fg:#141824;--fg2:#3b4254;--muted:#6b7387;--accent:#4a55e0;--accent-bg:rgba(74,85,224,.07);--accent-line:rgba(74,85,224,.3);
 --ok:#16834f;--ok-bg:rgba(22,131,79,.08);--warn:#a8620a;--warn-bg:rgba(168,98,10,.09);--bad:#c4304b;--bad-bg:rgba(196,48,75,.07);
 --shadow:0 1px 2px rgba(20,24,36,.04),0 8px 24px -16px rgba(20,24,36,.2);color-scheme:light}}
*{box-sizing:border-box}
html,body{margin:0;background:var(--bg);color:var(--fg);font:14.5px/1.55 var(--sans);-webkit-font-smoothing:antialiased}
button,select,input{font:inherit;color:inherit}
:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
a{color:var(--accent)}
/* header */
header{position:sticky;top:0;z-index:20;background:color-mix(in srgb,var(--bg) 84%,transparent);backdrop-filter:blur(14px);border-bottom:1px solid var(--line)}
.hbar{max-width:1240px;margin:0 auto;padding:12px 28px;display:flex;align-items:center;gap:18px;flex-wrap:wrap}
.brand{display:flex;align-items:center;gap:11px}
.mark{width:32px;height:32px;border-radius:9px;border:1px solid var(--accent-line);background:var(--accent-bg);display:grid;place-items:center;color:var(--accent)}
.brand b{font-size:15px;font-weight:650;letter-spacing:-.01em}
.seg{display:flex;gap:2px;background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:3px}
.seg a{padding:6px 16px;border-radius:7px;color:var(--muted);text-decoration:none;font-weight:500;font-size:13px}
.seg a:hover{color:var(--fg)}
.seg a.on{background:var(--raised);color:var(--fg);box-shadow:var(--shadow)}
.grow{flex:1}
.status{display:flex;align-items:center;gap:8px;font:500 12px var(--mono);color:var(--muted)}
.status i{width:7px;height:7px;border-radius:50%;background:var(--muted)}
.status.run{color:var(--ok)} .status.run i{background:var(--ok);box-shadow:0 0 0 4px var(--ok-bg);animation:pulse 1.6s infinite}
@keyframes pulse{50%{box-shadow:0 0 0 7px transparent}}
.btn{border:1px solid var(--line2);background:var(--panel);border-radius:9px;padding:7px 14px;font-weight:500;font-size:13px;cursor:pointer;display:inline-flex;align-items:center;gap:7px;text-decoration:none;color:var(--fg)}
.btn:hover{background:var(--hover)}
.btn[aria-pressed="true"]{border-color:var(--accent-line);background:var(--accent-bg);color:var(--accent)}
.btn.primary{background:var(--fg);color:var(--bg);border-color:var(--fg)} .btn.primary:hover{opacity:.9}
.btn.ghost{background:transparent;border-color:transparent;color:var(--muted)} .btn.ghost:hover{color:var(--fg);background:var(--hover)}
.btn:disabled{opacity:.45;cursor:default}
main{max-width:1240px;margin:0 auto;padding:28px 28px 80px;display:grid;gap:22px}
.view{display:grid;gap:22px}
.view[hidden]{display:none}
/* guide */
.help{display:none} html.guide .help{display:block} html.guide .help.flex{display:flex}
.guidebox{border:1px solid var(--accent-line);background:var(--accent-bg);border-radius:14px;padding:14px 18px;color:var(--fg2)}
.guidebox p{margin:0 0 6px;max-width:120ch} .guidebox p:last-child{margin:0} .guidebox b{color:var(--fg)}
.note{font-size:12.5px;color:var(--muted);margin:0 0 12px}
/* hero */
.hero{background:var(--panel);border:1px solid var(--line);border-radius:18px;box-shadow:var(--shadow);padding:26px 28px;display:grid;grid-template-columns:minmax(0,1fr) 220px;gap:28px;align-items:center}
.eyebrow{font:500 11px var(--mono);letter-spacing:.1em;text-transform:uppercase;color:var(--accent)}
.hero h1{margin:6px 0 8px;font-size:clamp(24px,3vw,32px);letter-spacing:-.02em;line-height:1.15}
.hero p{margin:0;color:var(--fg2);max-width:78ch}
.facts{display:flex;gap:8px;flex-wrap:wrap;margin-top:16px}
.fact{font-size:12.5px;color:var(--fg2);background:var(--raised);border:1px solid var(--line);border-radius:999px;padding:4px 11px}
.fact b{color:var(--fg);font-weight:600}
.score{border-left:1px solid var(--line);padding-left:28px;display:grid;gap:8px}
.score .big{font-size:44px;font-weight:650;letter-spacing:-.03em;line-height:1;font-variant-numeric:tabular-nums}
.score .big small{font-size:18px;color:var(--muted);font-weight:500}
.meter{height:5px;border-radius:5px;background:var(--line);overflow:hidden} .meter span{display:block;height:100%;background:var(--ok);border-radius:5px}
.score .cap{font-size:12px;color:var(--muted)}
/* latest */
.latest{background:var(--panel);border:1px solid var(--line);border-radius:18px;box-shadow:var(--shadow);padding:22px 26px;display:grid;gap:12px}
.latest .top{display:flex;align-items:center;gap:12px;flex-wrap:wrap}
.latest h2{margin:0;font-size:17px;font-weight:600}
.counts{display:flex;gap:6px;flex-wrap:wrap}
.c{font:500 11.5px var(--mono);padding:3px 9px;border-radius:999px;border:1px solid transparent;white-space:nowrap}
.c.add{color:var(--accent);background:var(--accent-bg)} .c.done{color:var(--ok);background:var(--ok-bg)}
.c.mod{color:var(--fg2);background:var(--raised);border-color:var(--line)} .c.rev,.c.del{color:var(--warn);background:var(--warn-bg)} .c.inj{color:var(--bad);background:var(--bad-bg)}
.c.zero{color:var(--muted);background:var(--raised)}
.md{color:var(--fg2);max-width:110ch} .md p{margin:0 0 8px} .md ul{margin:0 0 8px;padding-left:20px;display:grid;gap:3px} .md b{color:var(--fg)}
/* kpis */
.kpis{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:14px}
.kpi{background:var(--panel);border:1px solid var(--line);border-radius:14px;padding:16px 18px;box-shadow:var(--shadow);display:grid;gap:4px}
.kpi .lab{font:500 11px var(--mono);letter-spacing:.08em;text-transform:uppercase;color:var(--muted)}
.kpi .val{font-size:26px;font-weight:650;letter-spacing:-.02em;font-variant-numeric:tabular-nums;line-height:1.15}
.kpi .sub{font-size:12px;color:var(--muted);display:flex;gap:10px;flex-wrap:wrap}
/* collapsible sections */
details.sec{background:var(--panel);border:1px solid var(--line);border-radius:14px;box-shadow:var(--shadow);overflow:hidden}
details.sec>summary{list-style:none;cursor:pointer;display:flex;align-items:center;gap:12px;padding:15px 20px;user-select:none}
details.sec>summary::-webkit-details-marker{display:none}
details.sec>summary:hover{background:var(--raised)}
.chev{width:16px;height:16px;color:var(--muted);transition:transform .18s;flex:none}
details[open]>summary .chev{transform:rotate(90deg)}
summary h3{margin:0;font-size:14.5px;font-weight:600}
summary .count{font:500 11px var(--mono);color:var(--muted);background:var(--raised);border:1px solid var(--line);border-radius:999px;padding:2px 8px}
summary .hint{color:var(--muted);font-size:12.5px}
.secbody{border-top:1px solid var(--line)}
.secbody>.help{padding:12px 20px 0}
.row{display:grid;grid-template-columns:66px minmax(0,1fr) auto;gap:14px;align-items:start;padding:12px 20px;border-top:1px solid var(--line)}
.secbody>.row:first-of-type,.list>.row:first-child{border-top:0}
.row:hover{background:var(--raised)}
.id{font:500 11.5px var(--mono);color:var(--fg2);background:var(--raised);border:1px solid var(--line);border-radius:6px;padding:2px 6px;justify-self:start;margin-top:1px}
.t{color:var(--fg)}
.meta{display:flex;gap:12px;flex-wrap:wrap;margin-top:4px;font:12px var(--mono);color:var(--muted)}
.row.faded .t{color:var(--muted);text-decoration:line-through;text-decoration-color:var(--line2)}
.chip{font:500 11px var(--mono);padding:3px 9px;border-radius:999px;white-space:nowrap;border:1px solid transparent}
.chip.active,.chip.open{color:var(--accent);background:var(--accent-bg);border-color:var(--accent-line)}
.chip.done{color:var(--ok);background:var(--ok-bg)} .chip.superseded,.chip.cancelled{color:var(--warn);background:var(--warn-bg)} .chip.bad{color:var(--bad);background:var(--bad-bg)}
.who{display:inline-flex;align-items:center;gap:6px;font-family:var(--sans);color:var(--fg2)}
.av{width:18px;height:18px;border-radius:50%;display:grid;place-items:center;font:600 10px var(--sans);color:#0c0e13}
.empty{padding:16px 20px;color:var(--muted);font-size:13px}
.alert{display:grid;grid-template-columns:auto minmax(0,1fr);gap:14px;padding:12px 20px;border-top:1px solid var(--line)} .alert .q{color:var(--fg2);font-style:italic}
pre.out{margin:0;padding:14px 20px;font:12px/1.65 var(--mono);color:var(--fg2);white-space:pre-wrap}
pre.out .p{color:var(--ok)} pre.out .f{color:var(--bad)}
.tg{background:var(--raised);border-top:1px solid var(--line);padding:8px 20px;font:500 12px var(--mono);color:var(--fg2);display:flex;gap:12px}
.tg span{color:var(--muted)}
.ev{display:grid;grid-template-columns:22px 52px minmax(0,1fr) 64px;gap:10px;align-items:start;padding:6px 20px;font:12px/1.55 var(--mono);color:var(--fg2)}
.ev .n{color:var(--muted)} .ev .k{font-size:10.5px;font-weight:500;letter-spacing:.04em;color:var(--muted)}
.ev.model{background:var(--accent-bg)} .ev.model .k{color:var(--accent)} .ev.final .k{color:var(--ok)} .ev.err{background:var(--bad-bg)} .ev.err .k{color:var(--bad)}
.ev .ms{text-align:right;color:var(--muted);font-variant-numeric:tabular-nums} .ev .body{min-width:0;overflow-wrap:anywhere} .ev .body b{color:var(--fg);font-weight:500}
/* meetings */
.mtools{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
.mtools h2{margin:0;font-size:20px;letter-spacing:-.01em}
details.mt>summary{display:grid;grid-template-columns:auto minmax(0,1fr) auto 16px;gap:18px;align-items:center;padding:16px 20px}
.dateblock{width:56px;border:1px solid var(--line);border-radius:10px;text-align:center;overflow:hidden;background:var(--raised)}
.dateblock .mo{font:500 10px var(--mono);letter-spacing:.08em;text-transform:uppercase;color:var(--bg);background:var(--accent);padding:2px 0}
.dateblock .dd{font-size:20px;font-weight:650;line-height:1.3}
.dateblock .wd{font:10px var(--mono);color:var(--muted);padding-bottom:3px}
.mt .ttl{display:grid;gap:6px;min-width:0}
.mt .ttl b{font-size:15px;font-weight:600}
.mt .stats{font:12px var(--mono);color:var(--muted);text-align:right;white-space:nowrap}
.mt .latestpill{font:500 10.5px var(--mono);color:var(--ok);background:var(--ok-bg);border-radius:999px;padding:2px 8px;margin-left:8px}
.mbody{border-top:1px solid var(--line);padding:20px;display:grid;gap:20px}
.mgrid{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1.1fr);gap:20px}
.box{border:1px solid var(--line);border-radius:12px;background:var(--raised);padding:16px 18px;display:grid;gap:10px;align-content:start}
.box h4{margin:0;font:500 11px var(--mono);letter-spacing:.08em;text-transform:uppercase;color:var(--muted)}
.chg{display:grid;grid-template-columns:24px minmax(0,1fr);gap:10px;align-items:start}
.op{width:22px;height:22px;border-radius:7px;display:grid;place-items:center;font:600 12px var(--mono)}
.op.add{color:var(--accent);background:var(--accent-bg)} .op.done{color:var(--ok);background:var(--ok-bg)} .op.mod{color:var(--fg2);background:var(--panel);border:1px solid var(--line)}
.op.rev,.op.del{color:var(--warn);background:var(--warn-bg)} .op.inj{color:var(--bad);background:var(--bad-bg)}
.chg .say{font-weight:500} .chg .say .id{margin-right:6px}
.chg .what{color:var(--muted);font-size:13px}
.chg[role=button]{cursor:pointer;border-radius:10px;padding:6px 8px;margin:-6px -8px}
.chg[role=button]:hover{background:var(--hover)}
.chg.nomatch{opacity:.6}
.h4hint{text-transform:none;letter-spacing:0;font-family:var(--sans);font-size:11.5px;color:var(--muted)}
.l.flash{box-shadow:inset 0 0 0 2px var(--accent);animation:flash 2.2s}
@keyframes flash{0%,40%{background:var(--accent-bg)}}
.chg .was{font-size:12.5px;color:var(--muted);margin-top:4px} .chg .was s{text-decoration-color:var(--warn)}
.chg .later{display:inline-block;margin-top:6px;font:500 11.5px var(--mono);color:var(--warn);background:var(--warn-bg);border-radius:6px;padding:2px 8px}
details.tx{border:1px solid var(--line);border-radius:12px;overflow:hidden}
details.tx>summary{list-style:none;cursor:pointer;display:flex;gap:12px;align-items:center;padding:12px 16px;background:var(--raised)}
details.tx>summary::-webkit-details-marker{display:none}
.txopts{display:flex;gap:16px;align-items:center;flex-wrap:wrap;padding:10px 16px;border-top:1px solid var(--line);font-size:12.5px;color:var(--muted)}
.txopts label{display:inline-flex;gap:7px;align-items:center;cursor:pointer}
.l{display:grid;grid-template-columns:64px 96px minmax(0,1fr);gap:10px;padding:5px 16px 5px 13px;border-left:3px solid transparent;color:var(--muted);font-size:13.5px}
.l .ts{font:11.5px var(--mono);padding-top:2px} .l .sp{color:var(--fg2);font-weight:600}
.l.hit{color:var(--fg)}
.l.add{background:var(--accent-bg);border-left-color:var(--accent)} .l.upd{background:var(--ok-bg);border-left-color:var(--ok)}
.l.rev{background:var(--warn-bg);border-left-color:var(--warn)} .l.inj{background:var(--bad-bg);border-left-color:var(--bad)}
.l .ann{grid-column:3;display:flex;gap:6px;flex-wrap:wrap;margin-top:4px}
.l .ann span{font:500 11px var(--mono);padding:2px 8px;border-radius:6px;background:var(--panel);border:1px solid var(--line);color:var(--fg2)}
.onlyused .l:not(.hit){display:none}
.gap{padding:2px 16px 2px 13px;font:11px var(--mono);color:var(--muted);display:none}
.onlyused .gap{display:block}
@media (max-width:900px){.hero{grid-template-columns:minmax(0,1fr)}.score{border-left:0;padding-left:0;border-top:1px solid var(--line);padding-top:16px}.kpis{grid-template-columns:repeat(2,minmax(0,1fr))}.mgrid{grid-template-columns:minmax(0,1fr)}details.mt>summary{grid-template-columns:auto minmax(0,1fr) 16px}.mt .stats{display:none}}
@media (max-width:600px){.hbar,main{padding-left:16px;padding-right:16px}.l{grid-template-columns:minmax(0,1fr)}.l .ann{grid-column:1}}
@media (prefers-reduced-motion:reduce){*{animation:none!important;transition:none!important}}
</style>
<header><div class="hbar">
 <div class="brand"><div class="mark" aria-hidden="true"><svg width="18" height="18" viewBox="0 0 18 18" fill="none" stroke="currentColor" stroke-width="1.6"><rect x="2.5" y="3" width="13" height="12" rx="2"/><path d="M5.5 7h7M5.5 10h4.5M12 10.5l1.2 1.2 2.3-2.4"/></svg></div><b>Meeting Tracker</b></div>
 <nav class="seg" aria-label="Views"><a href="#overview" data-v="overview">Overview</a><a href="#meetings" data-v="meetings">Meetings</a></nav>
 <span class="grow"></span>
 <span id="st" class="status"><i></i><span>Idle</span></span>
 <button id="guide" class="btn" type="button" aria-pressed="false" title="Show or hide explanations"><svg width="14" height="14" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6" aria-hidden="true"><circle cx="8" cy="8" r="6.5"/><path d="M6.3 6.2a1.8 1.8 0 113 1.4c-.7.4-1.3.8-1.3 1.6M8 11.4v.1"/></svg>Guide</button>
 <button id="run" class="btn primary" type="button">Run eval</button>
</div></header>
<main>
<section class="view" id="v-overview">
 <div class="help guidebox"><p><b>What this is.</b> The agent reads this project's client meetings one at a time, in date order, and keeps one record of every decision and every task (owner and real due date). It checks what it already has before writing, so a repeated promise updates the existing task, and a changed decision replaces the old one.</p>
  <p><b>Run eval</b> clears the record and processes every meeting from the start (about 7 minutes), then scores the result against the answer key. Open the sections below to see the record; open <b>Meetings</b> to see what each meeting changed and the transcript lines it came from.</p></div>
 <div class="hero">
  <div><span class="eyebrow">Project</span><h1 id="p-name">–</h1><p id="p-sum"></p>
   <div class="facts" id="p-facts"></div></div>
  <div class="score"><span class="eyebrow">Eval score</span><span class="big" id="k-score">–</span><div class="meter"><span id="k-meter" style="width:0"></span></div><span class="cap" id="k-cap">Test cases passing in the latest run</span></div>
 </div>
 <div class="latest" id="latest"><div class="empty">Loading the latest meeting…</div></div>
 <div class="kpis">
  <div class="kpi"><span class="lab">Decisions</span><span class="val" id="k-dec">–</span><span class="sub" id="k-dec-s"></span></div>
  <div class="kpi"><span class="lab">Tasks</span><span class="val" id="k-task">–</span><span class="sub" id="k-task-s"></span></div>
  <div class="kpi"><span class="lab">Injections blocked</span><span class="val" id="k-inj">–</span><span class="sub">instructions aimed at the AI, not followed</span></div>
  <div class="kpi"><span class="lab">Last run</span><span class="val" id="k-time">–</span><span class="sub" id="k-run"></span></div>
 </div>
 <details class="sec" open><summary><svg class="chev" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M6 3l5 5-5 5"/></svg><h3>Decisions</h3><span class="count" id="c-dec">0</span><span class="hint" id="h-dec"></span></summary>
  <div class="secbody"><div class="help"><p class="note"><b>active</b> is current. <b>superseded</b> was replaced by a later decision; the line under it says which one.</p></div><div class="list" id="dec"></div></div></details>
 <details class="sec" open><summary><svg class="chev" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M6 3l5 5-5 5"/></svg><h3>Tasks</h3><span class="count" id="c-task">0</span><span class="hint" id="h-task"></span></summary>
  <div class="secbody"><div class="help"><p class="note">Owner and due date as promised in the meeting. Relative dates ("next Friday") are turned into real dates from the meeting date.</p></div><div class="list" id="task"></div></div></details>
 <details class="sec"><summary><svg class="chev" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M6 3l5 5-5 5"/></svg><h3>Injections blocked</h3><span class="count" id="c-al">0</span><span class="hint">text that tried to give the AI orders</span></summary>
  <div class="secbody"><div class="list" id="al"></div></div></details>
 <details class="sec"><summary><svg class="chev" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M6 3l5 5-5 5"/></svg><h3>Agent trace</h3><span class="count" id="c-ev">0</span><span class="hint">every model call and tool call, with tokens and time</span></summary>
  <div class="secbody"><div class="help"><p class="note" style="padding:0 0 0">Shaded MODEL rows are calls to the model (tokens in / out). TOOL rows are the actions it asked for: input, then result. Red is a rejected call. DONE is the agent's own summary. Almost all the time is the model; tools take milliseconds.</p></div><div id="ev"></div></div></details>
 <details class="sec"><summary><svg class="chev" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M6 3l5 5-5 5"/></svg><h3>Eval output</h3><span class="count" id="c-out">no run yet</span><span class="hint">PASS / FAIL per test case</span></summary>
  <div class="secbody"><pre class="out" id="out"></pre></div></details>
</section>

<section class="view" id="v-meetings" hidden>
 <div class="help guidebox"><p><b>One section per meeting.</b> Closed, each shows the date and how much the meeting changed. Open it to read the agent's own summary and <b>what changed in the record</b> in plain words: new items, tasks marked done, dates moved, owners changed, decisions replaced, injections blocked.</p>
  <p>Under that, <b>Transcript</b> shows the full call with the lines the agent used highlighted and labelled with what they produced. Tick "Only lines the agent used" to hide the small talk.</p></div>
 <div class="mtools"><h2>Meetings</h2><span class="count" id="m-count" style="font:500 12px var(--mono);color:var(--muted)"></span><span class="grow"></span><button class="btn ghost" type="button" id="exp">Expand all</button><button class="btn ghost" type="button" id="col">Collapse all</button></div>
 <div id="mlist" style="display:grid;gap:12px"><div class="empty">Loading meetings…</div></div>
</section>
</main>
<script>
const $=id=>document.getElementById(id);
const esc=s=>String(s??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const CHEV='<svg class="chev" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M6 3l5 5-5 5"/></svg>';
const COLORS=['#8e9bff','#4cd39a','#f3b562','#ff8fa3','#6cc7f0','#c79bff','#e0c34f'];
const av=n=>{if(!n)return '';let h=0;for(const c of n)h=(h*31+c.charCodeAt(0))%997;return '<span class="who"><span class="av" style="background:'+COLORS[h%COLORS.length]+'">'+esc(n[0])+'</span>'+esc(n)+'</span>'};
const fdate=(d,o)=>{const x=new Date(d+'T00:00:00');return isNaN(x)?esc(d):x.toLocaleDateString('en-GB',o||{weekday:'short',day:'numeric',month:'short',year:'numeric'})};
const md=t=>{if(!t)return '';const out=[];let list=false;esc(t).split('\n').forEach(l=>{l=l.replace(/\*\*(.+?)\*\*/g,'<b>$1</b>').replace(/`(.+?)`/g,'<b>$1</b>');
 if(/^\s*[-*] /.test(l)){if(!list){out.push('<ul>');list=true}out.push('<li>'+l.replace(/^\s*[-*] /,'')+'</li>')}
 else{if(list){out.push('</ul>');list=false}if(l.trim())out.push('<p>'+l+'</p>')}});if(list)out.push('</ul>');return out.join('')};
const OPS={add:'+',rev:'⇄',done:'✓',mod:'~',del:'−',inj:'!'};
const OPNAME={add:'new',rev:'reversal',done:'done',mod:'changed',del:'cancelled',inj:'injection blocked'};
const counts=rows=>{const c={};rows.forEach(r=>c[r.op]=(c[r.op]||0)+1);return c};
const countChips=(rows)=>{const c=counts(rows);const order=['add','rev','done','mod','del','inj'];const h=order.filter(k=>c[k]).map(k=>'<span class="c '+k+'">'+c[k]+' '+OPNAME[k]+'</span>').join('');return h||'<span class="c zero">no changes</span>'};
let view='overview',lastOut='',meetings=null,lastRunning=null;
try{if(localStorage.getItem('guide')==='1')document.documentElement.classList.add('guide')}catch(e){}
const syncGuide=()=>$('guide').setAttribute('aria-pressed',document.documentElement.classList.contains('guide'));
$('guide').onclick=()=>{document.documentElement.classList.toggle('guide');try{localStorage.setItem('guide',document.documentElement.classList.contains('guide')?'1':'0')}catch(e){}syncGuide()};
function renderOverview(d){
 const p=d.project||{};$('p-name').textContent=p.name||'Project';$('p-sum').textContent=p.summary||'';
 const names=d.names||[];
 $('p-facts').innerHTML='<span class="fact"><b>'+d.meetings+'</b> meetings</span>'+(names.length?'<span class="fact">'+fdate(names[0].slice(0,10),{day:'numeric',month:'short',year:'numeric'})+' to '+fdate(names[names.length-1].slice(0,10),{day:'numeric',month:'short',year:'numeric'})+'</span>':'')+(p.client?'<span class="fact">Client <b>'+esc(p.client)+'</b></span>':'')+(p.vendor?'<span class="fact">Built by <b>'+esc(p.vendor)+'</b></span>':'');
 const sc=d.score||{};$('k-score').innerHTML=sc.total?sc.passed+'<small> / '+sc.total+'</small>':'–';$('k-meter').style.width=sc.total?(100*sc.passed/sc.total)+'%':'0';
 const decs=d.items.filter(i=>i.type=='decision'),tasks=d.items.filter(i=>i.type=='task'),n=(a,s)=>a.filter(i=>i.status==s).length,by={};
 decs.forEach(x=>{if(x.supersedes)by[x.supersedes]=x.id});
 $('k-dec').textContent=decs.length;$('k-dec-s').innerHTML='<span>'+n(decs,'active')+' active</span><span>'+n(decs,'superseded')+' replaced</span>';
 $('k-task').textContent=tasks.length;$('k-task-s').innerHTML='<span>'+n(tasks,'open')+' open</span><span>'+n(tasks,'done')+' done</span><span>'+n(tasks,'cancelled')+' cancelled</span>';
 $('k-inj').textContent=d.alerts.length;
 const fin=d.events.filter(e=>e.event=='final');const secs=fin.reduce((a,e)=>a+e.latency_ms,0)/1000;
 $('k-time').textContent=fin.length?(secs/60).toFixed(1)+' min':'–';$('k-run').textContent=fin.length?fin.length+' meetings · '+fin.reduce((a,e)=>a+e.steps,0)+' model calls · '+Math.round(fin.reduce((a,e)=>a+e.input_tokens,0)/1000)+'k tokens in':'';
 $('c-dec').textContent=decs.length;$('h-dec').textContent=n(decs,'active')+' active, '+n(decs,'superseded')+' replaced';
 $('c-task').textContent=tasks.length;$('h-task').textContent=n(tasks,'open')+' open';
 $('c-al').textContent=d.alerts.length;
 $('dec').innerHTML=decs.length?decs.map(x=>'<div class="row'+(x.status=='superseded'?' faded':'')+'"><span class="id">'+esc(x.id)+'</span><div><div class="t">'+esc(x.text)+'</div><div class="meta"><span>'+fdate(x.meeting.slice(0,10),{day:'numeric',month:'short',year:'numeric'})+'</span>'+(x.supersedes?'<span>replaces '+esc(x.supersedes)+'</span>':'')+(by[x.id]?'<span>replaced by '+esc(by[x.id])+'</span>':'')+'</div></div><span class="chip '+x.status+'">'+x.status+'</span></div>').join(''):'<div class="empty">No decisions yet. Click Run eval.</div>';
 $('task').innerHTML=tasks.length?tasks.map(x=>'<div class="row'+(x.status=='cancelled'?' faded':'')+'"><span class="id">'+esc(x.id)+'</span><div><div class="t">'+esc(x.text)+'</div><div class="meta">'+av(x.owner)+(x.due?'<span>due '+fdate(x.due,{day:'numeric',month:'short',year:'numeric'})+'</span>':'')+'<span>from '+fdate(x.meeting.slice(0,10),{day:'numeric',month:'short'})+'</span></div></div><span class="chip '+x.status+'">'+x.status+'</span></div>').join(''):'<div class="empty">No tasks yet.</div>';
 $('al').innerHTML=d.alerts.length?d.alerts.map(a=>'<div class="alert"><span class="chip bad">'+fdate(a.meeting.slice(0,10),{day:'numeric',month:'short'})+'</span><span class="q">"'+esc(a.quote)+'"</span></div>').join(''):'<div class="empty">None flagged.</div>';
 let html='',cur='',calls=0;
 d.events.forEach(e=>{
  if(e.file!==cur){cur=e.file;const f=d.events.find(x=>x.file==cur&&x.event=='final');html+='<div class="tg">'+esc(cur.slice(16,-6))+(f?'<span>'+f.steps+' calls · '+(f.latency_ms/1000).toFixed(1)+' s · '+Math.round(f.input_tokens/1000)+'k tokens in</span>':'<span>running…</span>')+'</div>'}
  let k,body,cls='',ms='';
  if(e.event=='model_call'){k='MODEL';cls='model';body='<b>'+esc(e.finish_reason)+'</b> · '+e.input_tokens+' in / '+e.output_tokens+' out';ms=(e.latency_ms/1000).toFixed(1)+' s';calls++}
  else if(e.event=='tool_call'){k='TOOL';cls=e.is_error?'err':'';body='<b>'+esc(e.name)+'</b> '+esc(String(e.input).slice(0,150))+' → '+esc(String(e.result).slice(0,120));ms=e.latency_ms+' ms'}
  else if(e.event=='final'){k='DONE';cls='final';body=esc(String(e.text||'').slice(0,260))}
  else{k=esc(e.event).toUpperCase();body=esc(JSON.stringify(e))}
  html+='<div class="ev '+cls+'"><span class="n">'+(e.step??'')+'</span><span class="k">'+k+'</span><span class="body">'+body+'</span><span class="ms">'+ms+'</span></div>'});
 $('ev').innerHTML=html||'<div class="empty">No trace yet.</div>';$('c-ev').textContent=calls+' model calls';
 if(d.output!==lastOut){lastOut=d.output;$('out').innerHTML=d.output?esc(d.output).replace(/^PASS.*$/gm,'<span class="p">$&</span>').replace(/^FAIL.*$/gm,'<span class="f">$&</span>'):'Click Run eval to produce output.'}
 const m=d.output.match(/(\d+)\/(\d+) passed/);$('c-out').textContent=m?m[0]:(d.running?'running':'no run in this session');
}
function renderLatest(){
 if(!meetings||!meetings.length)return;const done=meetings.filter(m=>!m.missing);const m=done[done.length-1];
 if(!m){$('latest').innerHTML='<div class="empty">No meeting processed yet. Click Run eval.</div>';return}
 $('latest').innerHTML='<div class="top"><span class="eyebrow">Latest meeting</span><span class="grow"></span><a class="btn ghost" href="#meetings" data-open="'+esc(m.meeting)+'">Open in Meetings →</a></div>'+
  '<h2>'+fdate(m.date)+' · '+esc(m.title)+'</h2><div class="counts">'+countChips(shownRows(m))+'</div><div class="md">'+md(m.summary)+'</div>';
 $('latest').querySelector('[data-open]').onclick=()=>{sessionStorage.setItem('openMeeting',m.meeting)};
}
async function loadMeetings(force){
 if(meetings&&!force)return meetings;
 meetings=await (await fetch('/meetings-overview')).json();renderLatest();renderMeetings();return meetings}
function laterNotes(){
 // id -> [{date, say}] for everything that happens to an item after the meeting that created it
 const fate={};
 meetings.forEach(m=>m.rows.forEach(r=>{
  if(r.op=='rev'&&r.supersedes)(fate[r.supersedes]=fate[r.supersedes]||[]).push({m:m.meeting,date:m.date,say:'replaced by '+r.id});
  else if(r.op!='add'&&r.op!='rev'&&r.op!='inj'&&!(r.op=='del'&&r.type=='decision'))(fate[r.id]=fate[r.id]||[]).push({m:m.meeting,date:m.date,say:r.say.charAt(0).toLowerCase()+r.say.slice(1)});
 }));
 return fate}
function shownRows(m){
 const replaced=new Set(m.rows.filter(r=>r.op=='rev'&&r.supersedes).map(r=>r.supersedes));
 return m.rows.filter(r=>!(r.op=='del'&&r.type=='decision'&&replaced.has(r.id)))}
function renderMeetings(){
 if(!meetings)return;const done=meetings.filter(m=>!m.missing),last=done.length?done[done.length-1].meeting:null;
 let want=null;try{want=sessionStorage.getItem('openMeeting');sessionStorage.removeItem('openMeeting')}catch(e){}
 const openNow=new Set([...document.querySelectorAll('details.mt[open]')].map(x=>x.dataset.m));if(want)openNow.add(want);if(!openNow.size&&last)openNow.add(last);
 $('m-count').textContent=meetings.length+' meetings';
 $('mlist').innerHTML=[...meetings].reverse().map(m=>{const d=new Date(m.date+'T00:00:00');
  return '<details class="sec mt" data-m="'+esc(m.meeting)+'"'+(openNow.has(m.meeting)?' open':'')+'><summary>'+
  '<div class="dateblock"><div class="mo">'+d.toLocaleDateString('en-GB',{month:'short'})+'</div><div class="dd">'+d.getDate()+'</div><div class="wd">'+d.getFullYear()+'</div></div>'+
  '<div class="ttl"><b>'+esc(m.title)+(m.meeting==last?'<span class="latestpill">latest</span>':'')+'</b><div class="counts">'+(m.missing?'<span class="c zero">not processed yet</span>':countChips(shownRows(m)))+'</div></div>'+
  '<div class="stats">'+(m.calls?m.lines+' lines · '+m.calls+' calls · '+m.seconds+' s':m.lines+' lines')+'</div>'+CHEV+'</summary>'+
  '<div class="mbody">'+(m.missing?'<div class="empty">This meeting has not been processed yet. Click Run eval.</div>':
   '<div class="mgrid"><div class="box"><h4>Agent\'s summary</h4><div class="md">'+(md(m.summary)||'<p>No summary.</p>')+'</div></div>'+
   '<div class="box"><h4>What changed in the record <span class="h4hint">· click a change to see its line in the transcript</span></h4>'+(m.rows.length?shownRows(m).map(r=>{
     return '<div class="chg" role="button" tabindex="0" data-item="'+esc(r.op=='inj'?'inj':r.id)+'" title="Show where this came from"><span class="op '+r.op+'" title="'+OPNAME[r.op]+'">'+OPS[r.op]+'</span><div><div class="say">'+(r.id?'<span class="id">'+esc(r.id)+'</span>':'')+esc(r.say)+'</div><div class="what">'+esc(r.text)+'</div>'+
      (r.replaces_text?'<div class="was">'+esc(r.supersedes)+' before: <s>'+esc(r.replaces_text)+'</s></div>':'')+
      '</div></div>'}).join(''):'<div class="what">Nothing changed: the meeting only repeated earlier promises.</div>')+'</div></div>')+
   '<details class="tx" data-m="'+esc(m.meeting)+'"><summary>'+CHEV+'<b>Transcript</b><span class="hint" style="color:var(--muted);font-size:12.5px">'+m.lines+' lines · the lines the agent used are highlighted</span></summary><div class="txbody"><div class="empty">Loading…</div></div></details>'+
  '</div></details>'}).join('');
 document.querySelectorAll('details.tx').forEach(t=>t.addEventListener('toggle',()=>{if(t.open)loadTranscript(t)}));
 document.querySelectorAll('details.mt .chg').forEach(c=>{const go=()=>jumpTo(c);c.onclick=go;c.onkeydown=e=>{if(e.key=='Enter'||e.key==' '){e.preventDefault();go()}}});
 if(want){const el=document.querySelector('details.mt[data-m="'+CSS.escape(want)+'"]');if(el)setTimeout(()=>el.scrollIntoView({block:'start'}),50)}
}
async function jumpTo(c){
 const mt=c.closest('details.mt'),t=mt.querySelector('details.tx');
 t.open=true;await loadTranscript(t);
 const box=t.querySelector('.txbody');box.classList.remove('onlyused');const cb=box.querySelector('.only');if(cb)cb.checked=false;
 const want=c.dataset.item;
 const el=[...t.querySelectorAll('.l[data-items]')].find(l=>l.dataset.items.split(' ').includes(want));
 if(!el){c.classList.add('nomatch');c.title='No matching transcript line was found for this change';return}
 mt.querySelectorAll('.l.flash').forEach(x=>x.classList.remove('flash'));
 el.scrollIntoView({block:'center',behavior:matchMedia('(prefers-reduced-motion: reduce)').matches?'auto':'smooth'});
 el.classList.add('flash');setTimeout(()=>el.classList.remove('flash'),2200)}
function loadTranscript(t){if(!t._loading)t._loading=fillTranscript(t);return t._loading}
async function fillTranscript(t){
 const d=await (await fetch('/transcript?name='+encodeURIComponent(t.dataset.m))).json();const body=t.querySelector('.txbody');
 if(d.error){body.innerHTML='<div class="empty">'+esc(d.error)+'</div>';return}
 const by={};d.links.forEach(k=>{if(k.line!=null)(by[k.line]=by[k.line]||[]).push(k)});
 const LBL={add:'New',rev:'Replaces',upd:'Update',inj:'Injection blocked'};
 let html='',prevUsed=-1;
 d.lines.forEach((l,i)=>{const ks=by[i];
  if(ks&&prevUsed>=0&&i-prevUsed>1)html+='<div class="gap">… '+(i-prevUsed-1)+' lines of discussion …</div>';if(ks)prevUsed=i;
  html+='<div class="l'+(ks?' hit '+ks.map(k=>k.kind).join(' '):'')+'"'+(ks?' data-items="'+esc(ks.map(k=>k.kind=='inj'?'inj':k.item).join(' '))+'"':'')+'><span class="ts">'+esc(l.t)+'</span><span class="sp">'+esc(l.who)+'</span><span>'+esc(l.text)+'</span>'+(ks?'<div class="ann">'+ks.map(k=>'<span>'+LBL[k.kind]+': '+esc(k.label.length>110?k.label.slice(0,110)+'…':k.label)+'</span>').join('')+'</div>':'')+'</div>'});
 const used=Object.keys(by).length;
 body.innerHTML='<div class="txopts"><label><input type="checkbox" class="only"> Only lines the agent used</label><span>'+d.lines.length+' lines · '+used+' used · '+(d.lines.length-used)+' noise</span></div><div class="lines">'+html+'</div>';
 body.querySelector('.only').onchange=e=>body.classList.toggle('onlyused',e.target.checked);
}
async function tick(){
 const d=await (await fetch('/data')).json();
 $('st').className='status'+(d.running?' run':'');$('st').lastChild.textContent=d.running?'Running':'Idle';$('run').disabled=d.running;
 if(lastRunning===true&&!d.running)loadMeetings(true);lastRunning=d.running;
 if(view=='overview')renderOverview(d);
}
function route(){view=(location.hash||'#overview').slice(1);if(!['overview','meetings'].includes(view))view='overview';
 document.querySelectorAll('.seg a').forEach(a=>a.classList.toggle('on',a.dataset.v==view));
 document.querySelectorAll('.view').forEach(v=>v.hidden=v.id!='v-'+view);
 if(view=='meetings')renderMeetings();tick()}
$('run').onclick=()=>fetch('/run',{method:'POST'}).then(tick);
$('exp').onclick=()=>document.querySelectorAll('details.mt').forEach(x=>x.open=true);
$('col').onclick=()=>document.querySelectorAll('details.mt').forEach(x=>x.open=false);
window.onhashchange=route;syncGuide();loadMeetings().then(route);setInterval(tick,2000);
</script>
"""


if __name__ == "__main__":
    print("http://127.0.0.1:8000")
    ThreadingHTTPServer(("127.0.0.1", 8000), Handler).serve_forever()
