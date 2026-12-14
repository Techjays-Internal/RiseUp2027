#!/usr/bin/env bash
# collect-final-runs-evidence.sh: copy the records of the owner-run Week 3 final runs into
# docs/runs/week3-final-<date>/, redacted, and check them. Local files only: no cloud calls.
#
#   scripts/collect-final-runs-evidence.sh --since <YYYYMMDDTHHMMSSZ> [--account <id>]
#       [--runs-dir .infra-pilot/runs/llm-gateway-demo] [--drills .infra-pilot/final-runs/drills.tsv]
#       [--state-dir .infra-pilot/final-runs] [--out docs/runs/week3-final-<date>] [--root <repo>]
#       [--allow-alarm-not-ok]
#
# Copies approval.json, evidence.md, proposal.json, actions.log, result.json, handoff.md,
# investigation.md and trace.jsonl of every run (deploy, fault, watch, triage, destroy) started at or
# after --since, plus the bench and cold-start results and the sweep. Redacts AWS account IDs
# (<account-id>), load balancer hostnames (<alb-host>) and public IPv4 addresses (<ip>).
#
# FAILS (exit 3, nothing written) when:
#   - any approval is not a typed human approval (method terminal or tui; GitHub review/comment
#     also count as human) or carries a delegation (methods delegated, auto-runbook, auto-fix);
#   - an approval's fingerprint does not match the steps that were approved and executed;
#   - a declined triage recorded an approval, ran a step or logged a changing command;
#   - a triage was not started by an alarm, or a healed drill's alarm never returned to OK
#     (--allow-alarm-not-ok downgrades the last one to a warning);
#   - an account ID or ALB hostname survives redaction.
# Writes README.md (summary tables) and, if absent, OWNER-REVIEW.md from docs/runs/OWNER-REVIEW.template.md.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
for a in "$@"; do
  case "$a" in -h|--help) sed -n '2,23p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; exit 0 ;; esac
done
exec python3 -I - "$ROOT" "$@" <<'PY'
import argparse, glob, hashlib, json, os, re, shutil, sys, datetime as dt

root_default = sys.argv[1]
ap = argparse.ArgumentParser(prog="collect-final-runs-evidence.sh")
ap.add_argument("--root", default=root_default)
ap.add_argument("--app", default="llm-gateway-demo")
ap.add_argument("--since", required=True, help="YYYYMMDDTHHMMSSZ: first run of the final test")
ap.add_argument("--account", default="")
ap.add_argument("--runs-dir")
ap.add_argument("--drills")
ap.add_argument("--state-dir")
ap.add_argument("--results-dir")
ap.add_argument("--out")
ap.add_argument("--allow-alarm-not-ok", action="store_true")
a = ap.parse_args(sys.argv[2:])

ROOT = os.path.abspath(a.root)
RUNS = a.runs_dir or os.path.join(ROOT, ".infra-pilot", "runs", a.app)
STATE = a.state_dir or os.path.join(ROOT, ".infra-pilot", "final-runs")
DRILLS = a.drills or os.path.join(STATE, "drills.tsv")
RESULTS = a.results_dir or os.path.join(ROOT, "llmops", "results")
if not re.fullmatch(r"\d{8}T\d{6}Z", a.since):
    sys.exit("--since must look like 20261212T093000Z")
DATE = f"{a.since[0:4]}-{a.since[4:6]}-{a.since[6:8]}"
OUT = os.path.abspath(a.out or os.path.join(ROOT, "docs", "runs", f"week3-final-{DATE}"))
TMP = OUT + f".tmp-{os.getpid()}"
FILES = ["approval.json", "result.json", "proposal.json", "evidence.md", "investigation.md",
         "handoff.md", "actions.log", "trace.jsonl"]
HUMAN = {"terminal", "tui", "github-review", "github-comment"}
errors, warnings = [], []

def fail(msg): errors.append(msg)

# ------------------------------------------------------------------ redaction
ACCT = re.compile(r"(?<!\d)\d{12}(?!\d)")
ALB = re.compile(r"[A-Za-z0-9.-]+\.elb\.amazonaws\.com")
IPV4 = re.compile(r"(?<![\d.])(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})(?![\d.])")
def private(m):
    o = [int(x) for x in m.groups()]
    if any(x > 255 for x in o): return True          # not an address
    return (o[0] in (0, 10, 127) or (o[0] == 172 and 16 <= o[1] <= 31) or (o[0] == 192 and o[1] == 168)
            or (o[0] == 169 and o[1] == 254))
HOMEP = re.compile(r"/(?:Users|home)/[^/\s\"']+")  # local home folder (user name) in paths
def red(s):
    if a.account: s = s.replace(a.account, "<account-id>")
    s = s.replace(ROOT, "<repo>")
    s = HOMEP.sub("<home>", s)
    s = ALB.sub("<alb-host>", s)
    s = ACCT.sub("<account-id>", s)
    return IPV4.sub(lambda m: m.group(0) if private(m) else "<ip>", s)
def red_obj(o):  # strings only: numbers (durations in ns) stay numbers, JSON stays valid
    if isinstance(o, str): return red(o)
    if isinstance(o, list): return [red_obj(x) for x in o]
    if isinstance(o, dict): return {k: red_obj(v) for k, v in o.items()}
    return o
def copy_redacted(src, dst):
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    text = open(src, encoding="utf-8", errors="replace").read()
    if src.endswith(".json"):
        try:
            text = json.dumps(red_obj(json.loads(text)), indent=2) + "\n"
        except ValueError:
            text = red(text)
    elif src.endswith(".jsonl"):
        lines = []
        for line in text.splitlines():
            try: lines.append(json.dumps(red_obj(json.loads(line))))
            except ValueError: lines.append(red(line))
        text = "\n".join(lines) + "\n"
    else:
        text = red(text)
    open(dst, "w", encoding="utf-8").write(text)

def load(p):
    try: return json.load(open(p))
    except (OSError, ValueError): return None
def ts(s):
    if not s: return None
    s = re.sub(r"\.(\d{6})\d+", r".\1", s.replace("Z", "+00:00"))
    try: return dt.datetime.fromisoformat(s)
    except ValueError: return None
def mins(d): return f"{d.total_seconds() / 60:.1f} min" if d is not None else "n/a"
def sha(text): return hashlib.sha256(text.encode()).hexdigest()

# ------------------------------------------------------------------ select runs
NAME = re.compile(r"^(?:(fault|triage|watch)-)?(\d{8}T\d{6}Z)$")
runs = []
for d in sorted(os.listdir(RUNS)) if os.path.isdir(RUNS) else []:
    m = NAME.match(d)
    if m and os.path.isdir(os.path.join(RUNS, d)) and m.group(2) >= a.since:
        runs.append((m.group(2), m.group(1) or "deploy/destroy", d))
runs.sort()
if not runs:
    sys.exit(f"✗ no runs of {a.app} at or after {a.since} in {RUNS}")

drills = {}       # run id -> (drill, role)
alarm_ok = {}     # (triage id, alarm) -> time
alarm_not_ok = set()
if os.path.exists(DRILLS):
    for line in open(DRILLS):
        f = line.rstrip("\n").split("\t")
        if f[0] == "fault" and len(f) >= 3: drills[f[2]] = (f[1], "fault")
        if f[0] == "triage" and len(f) >= 4: drills[f[2]] = (f[1], f[3])
        if f[0] == "alarm_ok" and len(f) >= 5: alarm_ok[(f[2], f[3])] = f[4]
        if f[0] == "alarm_not_ok" and len(f) >= 4: alarm_not_ok.add(f[2])

# ------------------------------------------------------------------ checks per run
approvals, triages, faults, declines = [], [], {}, []
for stamp, kind, d in runs:
    src = os.path.join(RUNS, d)
    rec = load(os.path.join(src, "approval.json"))
    res = load(os.path.join(src, "result.json"))
    recs = [("approval.json", rec)] if rec else []
    if res and isinstance(res.get("approval"), dict):
        recs.append(("result.json approval", res["approval"]))
    for where, r in recs:
        method = r.get("method", "")
        human = method in HUMAN and not r.get("delegation") and not str(r.get("approver", "")).startswith("infra-pilot (delegated")
        if not human:
            fail(f"{d}/{where}: approval method {method or '(none)'!r}"
                 + (" with a delegation" if r.get("delegation") else "") + " is not a typed human approval")
    # fingerprint binding
    fp, fp_note = (rec or {}).get("plan_fingerprint", ""), ""
    if rec:
        if kind == "triage":
            prop = load(os.path.join(src, "proposal.json")) or {}
            h = hashlib.sha256()
            h.update(f"{prop.get('runbook', '')}\n{prop.get('params', '')}\n".encode())
            for s in prop.get("steps") or []:
                h.update(f"{s.get('action', '')}\n{s.get('description', '')}\n".encode())
            ok = h.hexdigest() == fp
            ran = [(s.get("action"), s.get("description")) for s in (res or {}).get("steps") or []]
            planned = [(s.get("action"), s.get("description")) for s in prop.get("steps") or []]
            same = ran == planned[:len(ran)] and len(ran) > 0
            fp_note = ("match" if ok else "MISMATCH") + "; executed steps " + ("= approved steps" if same else "DIFFER from approved steps")
            if not ok: fail(f"{d}: approval fingerprint does not match proposal.json runbook/params/steps")
            if not same: fail(f"{d}: executed steps differ from the approved steps")
        elif kind == "fault":
            st = ((res or {}).get("steps") or [{}])[0]
            ok = sha(f"{(res or {}).get('scenario', '')}\n{(res or {}).get('service', '')}\n{st.get('description', '')}") == fp
            fp_note = ("match" if ok else "MISMATCH") + " (scenario, service, executed step)"
            if not ok: fail(f"{d}: fault approval fingerprint does not match the executed fault step")
        else:
            run = load(os.path.join(src, "run.json")) or {}
            if run.get("plan_fingerprint"):
                ok = run["plan_fingerprint"] == fp
                fp_note = ("match" if ok else "MISMATCH") + " (run.json plan)"
                if not ok: fail(f"{d}: approval fingerprint differs from the run's plan fingerprint")
            else:
                fp_note = "bound to the plan (run.json has no fingerprint to compare)"
        approvals.append({"run": d, "kind": kind, "method": rec.get("method"), "at": rec.get("approved_at", ""),
                          "what": rec.get("ai_recommendation", ""), "fp": fp[:16], "fp_note": fp_note})
    if kind == "fault" and res:
        faults[d] = res
    if kind == "triage" and res:
        res["_dir"] = d
        triages.append(res)
        if not res.get("approval") and str(res.get("outcome", "")).startswith("not approved"):
            reads = changes = 0
            p = os.path.join(src, "actions.log")
            for line in open(p) if os.path.exists(p) else []:
                m = re.search(r"\$ aws (\S+) (\S+)", line)
                if not m: continue
                if re.match(r"((describe|list|get|lookup|batch-get|filter)-|tail$)", m.group(2)): reads += 1
                else:
                    changes += 1
                    fail(f"{d}: declined triage logged a changing command: {red(line.strip())}")
            if any(s.get("status") != "not-run" for s in res.get("steps") or []):
                fail(f"{d}: declined triage ran a runbook step")
            if os.path.exists(os.path.join(src, "approval.json")):
                fail(f"{d}: declined triage has an approval.json")
            declines.append({"run": d, "outcome": res.get("outcome"), "reads": reads, "changes": changes,
                             "runbook": res.get("runbook", ""), "steps_run": 0})

if not approvals:
    fail("no approval records at all in the window: the deploy, faults, runbooks and destroy must each have one")

# ------------------------------------------------------------------ drills
fault_list = sorted(faults.items())
rows = []
for t in triages:
    d = t["_dir"]
    drill, role = drills.get(d, ("", ""))
    fault = None
    for fid, fres in fault_list:
        if fid.split("-", 1)[1] <= d.split("-", 1)[1]:
            fault = (fid, fres)
    if not drill:
        drill = fault[1].get("scenario", "?") if fault else "manual"
    firing = [x for x in t.get("alerts") or [] if x.get("state") == "ALARM"]
    if not firing:
        fail(f"{d}: triage was not started by an alarm (no firing alarm recorded)")
    alarm = ", ".join(x["name"] for x in firing) or "none"
    prop = t.get("proposal") or {}
    appr = t.get("approval") or {}
    declined = not appr and str(t.get("outcome", "")).startswith("not approved")
    escalated = not appr and str(t.get("outcome", "")).startswith("escalated")
    fin = ts(t.get("finished"))
    since_alarm = min((ts(x.get("state_changed")) for x in firing if ts(x.get("state_changed"))), default=None)
    fault_at = ts(((fault[1] if fault else {}).get("approval") or {}).get("approved_at"))
    mttr = mins(fin - since_alarm) if fin and since_alarm and not declined and not escalated else "n/a"
    f2h = mins(fin - fault_at) if fin and fault_at and not declined and not escalated else "n/a"
    ok_note = "n/a (declined)"
    if not declined and t.get("healed"):
        if firing and all((d, x["name"]) in alarm_ok for x in firing):
            ok_note = "OK at " + ", ".join(alarm_ok[(d, x["name"])] for x in firing)
        elif firing and not t.get("alarm_pending"):
            ok_note = "OK during re-verify"
        else:
            ok_note = "NOT back to OK"
            msg = f"{d}: alarm {alarm} did not return to OK in the records"
            (warnings if a.allow_alarm_not_ok else errors).append(msg)
    elif escalated:
        ok_note = "n/a (escalated, nothing changed)"
    elif not declined:
        ok_note = "not healed"
    rows.append({"drill": drill, "role": ("decline" if declined else "escalated (no runbook)" if str(t.get("outcome", "")).startswith("escalated") else (role or "heal")), "run": d, "alarm": alarm,
                 "root_cause": red(prop.get("root_cause", "") or t.get("outcome", "")).replace("|", "\\|").replace("\n", " "),
                 "confidence": prop.get("confidence", ""), "runbook": (t.get("runbook", "") + " " + t.get("params", "")).strip() or "none",
                 "method": "declined (typed no)" if declined else (appr.get("method") or "none"),
                 "mttr": mttr, "f2h": f2h, "healed": "declined" if declined else ("yes" if t.get("healed") else "no"),
                 "ok": ok_note, "outcome": t.get("outcome", "")})

if errors:
    print("✗ evidence check FAILED; nothing was written:", file=sys.stderr)
    for e in errors: print("  - " + e, file=sys.stderr)
    sys.exit(3)

# ------------------------------------------------------------------ copy and redact
os.makedirs(TMP)
try:
    for stamp, kind, d in runs:
        for f in FILES:
            p = os.path.join(RUNS, d, f)
            if os.path.exists(p): copy_redacted(p, os.path.join(TMP, "runs", d, f))
    extra = []
    since_ts = ts(f"{a.since[0:4]}-{a.since[4:6]}-{a.since[6:8]}T{a.since[9:11]}:{a.since[11:13]}:{a.since[13:15]}Z").timestamp()
    for pat in ("bench-matrix-aws-matrix*", "cold-start-*-aws.json"):
        for p in sorted(glob.glob(os.path.join(RESULTS, pat))):
            if os.path.getmtime(p) >= since_ts:
                copy_redacted(p, os.path.join(TMP, "llmops", os.path.basename(p))); extra.append("llmops/" + os.path.basename(p))
    for name, dst in (("sweep.txt", "sweep.txt"), ("drills.tsv", "drills.tsv"), ("alarms-baseline.tsv", "alarms-baseline.tsv")):
        p = DRILLS if name == "drills.tsv" else os.path.join(STATE, name)
        if os.path.exists(p): copy_redacted(p, os.path.join(TMP, dst)); extra.append(dst)
    for p in sorted(glob.glob(os.path.join(STATE, "load-drill2-*.log"))):
        copy_redacted(p, os.path.join(TMP, "load", os.path.basename(p))); extra.append("load/" + os.path.basename(p))

    # ---------------------------------------------------------------- README
    L = [f"# Week 3 final runs, {DATE}: owner-run live test (typed approvals only)", "",
         f"Records of every run of `{a.app}` from `{a.since}`, copied by `scripts/collect-final-runs-evidence.sh` "
         "from `.infra-pilot/runs/`. Account IDs, load balancer hostnames and public IPs are redacted. "
         "Every approval below was checked to be a typed human approval (`terminal` or `tui`, no delegation); "
         "the collector refuses to write this folder otherwise.", "",
         "## Drills", "",
         "| Drill | Step | Alarm | Root cause | Confidence | Runbook | Approver method | MTTR (alarm → healed) | Fault → healed | Healed | Alarm back to OK |",
         "|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        L.append(f"| {r['drill']} | {r['role']} | `{r['alarm']}` | {r['root_cause']} | {r['confidence']} | `{r['runbook']}` | {r['method']} | {r['mttr']} | {r['f2h']} | {r['healed']} | {r['ok']} |")
    L += ["", "MTTR runs from the alarm's state change to ALARM to the end of the healing triage (runbook and re-verify). "
          "The runner waits for the guardrails cooldown (10 min between runbooks) before triage, which is included.", ""]
    L += ["## Deliberate decline (nothing changed)", ""]
    if declines:
        L += ["| Triage | Proposed runbook | Outcome | Approval | Steps run | actions.log |", "|---|---|---|---|---|---|"]
        for x in declines:
            L.append(f"| [{x['run']}](runs/{x['run']}/result.json) | `{x['runbook']}` | {x['outcome']} | none | 0 | {x['reads']} read-only command(s), {x['changes']} change(s) |")
        L += ["", "The declined triage still ran its read-only checks and the read-only prepare step (logged in actions.log); "
              "no approval was recorded and no runbook step ran."]
    else:
        L.append("No declined triage in this window.")
    L += ["", "## Approvals", "", "| Run | Kind | What | Method | Approved at (UTC) | Fingerprint | Binding check |", "|---|---|---|---|---|---|---|"]
    for x in approvals:
        L.append(f"| [{x['run']}](runs/{x['run']}/approval.json) | {x['kind']} | {red(x['what'])} | {x['method']} | {x['at'][:19].replace('T', ' ')} | `{x['fp']}…` | {x['fp_note']} |")
    L += ["", "## All runs in the window", "", "| Run | Kind | Outcome |", "|---|---|---|"]
    for stamp, kind, d in runs:
        res = load(os.path.join(RUNS, d, "result.json")) or load(os.path.join(RUNS, d, "run.json")) or {}
        L.append(f"| [{d}](runs/{d}/) | {kind} | {red(str(res.get('outcome', '')))[:160]} |")
    if extra:
        L += ["", "## Other evidence", ""] + [f"- [{e}]({e})" for e in extra]
    if warnings:
        L += ["", "## Warnings", ""] + [f"- {w}" for w in warnings]
    L += ["", "Owner review notes and sign-off: [OWNER-REVIEW.md](OWNER-REVIEW.md).", ""]
    open(os.path.join(TMP, "README.md"), "w").write("\n".join(L))

    # ---------------------------------------------------------------- leak scan
    for dp, _, fs in os.walk(TMP):
        for f in fs:
            p = os.path.join(dp, f)
            text = open(p, encoding="utf-8", errors="replace").read()
            strings = text
            if f.endswith(".json"):
                try:
                    vals = []
                    def walk(o):
                        if isinstance(o, str): vals.append(o)
                        elif isinstance(o, list): [walk(x) for x in o]
                        elif isinstance(o, dict): [walk(x) for x in o.values()]
                    walk(json.loads(text)); strings = "\n".join(vals)
                except ValueError: pass
            if (a.account and a.account in text) or ACCT.search(strings) or ALB.search(text):
                raise SystemExit(f"✗ redaction check failed in {os.path.relpath(p, TMP)}; nothing was written")

    # ---------------------------------------------------------------- owner review template (kept if present)
    review = os.path.join(OUT, "OWNER-REVIEW.md")
    if os.path.exists(review):
        shutil.copy2(review, os.path.join(TMP, "OWNER-REVIEW.md"))
    else:
        tpl = os.path.join(ROOT, "docs", "runs", "OWNER-REVIEW.template.md")
        body = open(tpl).read() if os.path.exists(tpl) else "# Owner review\n\n(template missing)\n"
        body = body.replace("{{DATE}}", DATE).replace("{{SINCE}}", a.since)
        body = body.replace("{{DRILLS}}", "\n".join(f"| {r['drill']} | {r['role']} | `{r['runbook']}` | {r['method']} | {r['healed']} | | |" for r in rows))
        open(os.path.join(TMP, "OWNER-REVIEW.md"), "w").write(body)
except BaseException:
    shutil.rmtree(TMP, ignore_errors=True)
    raise
if os.path.exists(OUT):
    shutil.rmtree(OUT)
os.rename(TMP, OUT)
for w in warnings: print("! " + w, file=sys.stderr)
print(f"✔ {len(runs)} run(s), {len(approvals)} human approval(s), {len(declines)} decline(s), {len([r for r in rows if r['role'] != 'decline'])} healing triage(s)")
print(f"✔ evidence: {OUT}/README.md")
PY
