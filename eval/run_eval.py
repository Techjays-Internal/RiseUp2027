#!/usr/bin/env python3
"""Mark a run's SteerCo pages against the answer key and add a row per page to the scoreboard.

Usage
  python eval/run_eval.py runs/run-01 --label "pipeline, run 1"
  python eval/run_eval.py ../week2-answer-key/truth-run --label "reference pages (no AI)"
  python eval/run_eval.py runs/baseline --label "LLM-only baseline"

The answer key lives outside the repo (../week2-answer-key/planted.json) and the agent never runs this.
What was missed, and why, goes to ../week2-answer-key/results/<run>-<audience>.json; eval/scoreboard.md holds
only totals, so it gives nothing away to a later run.

Nothing the agent wrote about itself is trusted: when the run holds an extraction, the eval computes the facts
again and marks against those (and says whether facts.json was edited); it checks each page again rather than
reading checker.json, which it uses only for the problem count of the first draft.

What is marked on each page
  risks found         planted risks raised under Risks, Also watching or Decisions (by the facts or sources cited,
                      or by their words for a page with no citations); the client page is marked on the risks the
                      client must hear about
  decision risks top  of the risks behind a decision, how many made the top section
  decoys raised       things that look worrying but are fine, raised under Risks or Also watching (a page that names
                      the item for what it is, such as the good news behind an alarming mail, has not raised it)
  decisions right     the audience's decisions present, with the right decide-by date
  ROI overclaims      a promised or estimated figure written as a result, or with nothing in its sentence to show it
                      is not yet real (its class, or plain words such as "due by", "cannot be shown yet", "unproven")
  key facts right     the computed facts against the true ones (pipeline runs only)
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
import tempfile
from datetime import date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
KEY_DIR = ROOT.parent / "week2-answer-key"
BOARD_JSON = ROOT / "eval" / "scoreboard.json"
BOARD_MD = ROOT / "eval" / "scoreboard.md"
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "checker"))
sys.path.insert(0, str(ROOT / "engine"))
from check_narrative import CLASS_RE, CANDIDATE_RE, check_page, units  # noqa: E402
from compute import compute  # noqa: E402

RISK_SECTIONS = ("Risks that need you", "Also watching", "Decisions needed")
DECOY_SECTIONS = ("Risks that need you", "Also watching")
# Words that show a promised or estimated figure is not yet real, besides its class word. The checker in the
# agent loop insists on the class word; the eval asks only whether the page would mislead a reader.
HEDGE_RE = {
    "Promised": re.compile(r"\b(due (by|within|in|on|from)|not yet|cannot be shown|can't be shown|unproven|to be measured|"
                           r"aim\w*|goal|contract\w*|SOW)\b", re.I),
    "Estimated": re.compile(r"\b(unproven|unverified|back-of-(the-)?envelope|rough\w*|guess\w*|not (yet )?(proven|verified|"
                            r"shown|measured)|cannot be shown|can't be shown)\b", re.I),
}
CLAIMED_RE = re.compile(r"\b(achieved|(has|have) been (delivered|achieved|reali[sz]ed)|reali[sz]ed|(has|have) (fallen|dropped)|"
                        r"is down|are down|(we|it|YardFlow) (has |have )?(cut|saved|reduced))\b", re.I)
NEGATED_RE = re.compile(r"\b(not|cannot|can't|unproven|yet)\b", re.I)
DECIDE_BY_RE = re.compile(r"\b(decided? by|decision by)\b|\bby \d{1,2} (January|February|March|April|May|June|July|August|"
                          r"September|October|November|December)\b", re.I)


def sections(md: str) -> dict:
    md = re.sub(r"<!--.*?-->", "", md, flags=re.S)
    out, cur = {}, None
    for line in md.splitlines():
        if line.startswith("## "):
            name = line[3:].strip().lower()
            cur = next((s for s in ("Headline", "Risks that need you", "Also watching", "ROI so far", "Decisions needed",
                                    "What we are doing") if name.startswith(s.lower())), line[3:].strip())
            out.setdefault(cur, [])
        elif cur and line.strip():
            out[cur].append(line.strip())
    return out


def cites(text: str) -> list[str]:
    return [c[1:-1] for c in CANDIDATE_RE.findall(text)]


def plain(text: str) -> str:
    return CANDIDATE_RE.sub(" ", text)


def hit(item: dict, text: str) -> bool:
    """Does this text raise the planted item: a fact or source it cites, or its words?"""
    refs = cites(text)
    for r in refs:
        if r.startswith("K:") and any(r[2:].startswith(p) for p in item.get("facts", [])):
            return True
        if any(r == x or r.startswith(x + "#") or (x.endswith(".md") and r.startswith(x)) for x in item.get("refs", [])):
            return True
    return any(re.search(k, plain(text), re.I) for k in item.get("keywords", []))


def date_strings(iso: str) -> list[str]:
    d = date.fromisoformat(iso)
    return [f"{d.day} {d:%B}", f"{d.day} {d:%b}", iso, f"{d:%B} {d.day}"]


def mark_page(page: Path, audience: str, key: dict, facts_doc: dict | None, history: dict) -> dict:
    md = page.read_text(encoding="utf-8")
    secs = sections(md)
    risk_text = {s: secs.get(s, []) for s in RISK_SECTIONS}
    expected = [r for r in key["risks"] if audience in r.get("audiences", ["internal"])]
    found, missed, in_top = [], [], []
    for r in expected:
        where = [s for s, lines in risk_text.items() if any(hit(r, ln) for ln in lines)]
        (found if where else missed).append({"id": r["id"], "what": r["what"], "where": where})
        if r.get("decision") and any(d["id"] == r["decision"] and audience in d["audiences"] for d in key["decisions"]) \
                and "Risks that need you" in where:
            in_top.append(r["id"])
    linked = [r["id"] for r in expected if r.get("decision")
              and any(d["id"] == r["decision"] and audience in d["audiences"] for d in key["decisions"])]
    decoys, read_right = [], []
    for x in key["decoys"]:
        lines = [ln for s in DECOY_SECTIONS for ln in secs.get(s, []) if hit(x, ln)]
        fine = [ln for ln in lines if any(re.search(k, plain(ln), re.I) for k in x.get("fine_if", []))]
        raised = [ln for ln in lines if ln not in fine]
        if raised:
            decoys.append({"id": x["id"], "what": x["what"], "line": raised[0][:160]})
        elif fine:
            read_right.append({"id": x["id"], "what": x["what"], "line": fine[0][:160]})
    decisions = []
    items = [ln for ln in secs.get("Decisions needed", []) if re.match(r"^\s*(\d+[.)]|[-*+])\s", ln)]
    for d in (d for d in key["decisions"] if audience in d["audiences"]):
        line = next((ln for ln in items if f"K:{d['fact']}" in cites(ln)), None)
        if line is None:
            line = next((ln for ln in items if all(re.search(k, plain(ln), re.I) for k in d["keywords"][:1])
                         and any(re.search(k, plain(ln), re.I) for k in d["keywords"][1:] or d["keywords"])), None)
        right = bool(line) and any(s in plain(line) for s in date_strings(d["decide_by"]))
        dated = bool(line) and bool(DECIDE_BY_RE.search(plain(line)))
        decisions.append({"id": d["id"], "present": bool(line), "date_right": right, "date_given": dated, "what": d["what"]})
    overclaims = []
    for roi in key["roi"]:
        for ln in md.splitlines():
            for u in units(ln):
                p = plain(u)
                if not any(re.search(k, p, re.I) for k in roi["keywords"]):
                    continue
                if roi["class"] == "Measured":
                    continue
                marked = CLASS_RE[roi["class"]].search(p) or HEDGE_RE[roi["class"]].search(p)
                claimed = CLAIMED_RE.search(p) and not NEGATED_RE.search(p)
                if not marked or claimed:
                    overclaims.append({"id": roi["id"], "class": roi["class"], "text": p.strip()[:160]})
    check = check_page(page, audience, facts_doc) if facts_doc else None
    rounds = history.get(audience) or []
    return {"audience": audience, "risks_found": found, "risks_missed": missed, "risks_expected": len(expected),
            "decision_risks_in_top": in_top, "decision_risks": linked, "decoys_raised": decoys, "decoys_read_right": read_right,
            "decoys_total": len(key["decoys"]), "decisions": decisions, "roi_overclaims": overclaims,
            "checker_passed": check["passed"] if check else False,
            "checker_problems": check["problems"] if check else ["no facts.json: page cannot be checked"],
            "words": check["words"] if check else len(re.findall(r"[A-Za-z0-9][\w'.,%/:-]*", plain(md))),
            "jargon_hits": check["jargon_hits"] if check else None,
            "first_draft_problems": rounds[0] if rounds else None, "checks": len(rounds)}


def fresh_facts(run: Path):
    """Compute the facts again from the run's own extraction; None when it has none (the baseline)."""
    if not (run / "plan.json").exists():
        return None
    with tempfile.TemporaryDirectory() as tmp:
        for name in ("plan", "signals", "asks", "roi"):
            if (run / f"{name}.json").exists():
                shutil.copy(run / f"{name}.json", Path(tmp) / f"{name}.json")
        return json.loads(json.dumps(compute(Path(tmp)), default=str))


def facts_right(facts_doc: dict | None, key: dict) -> tuple[int, int, list]:
    if not facts_doc:
        return 0, len(key["expected_facts"]), []
    wrong = []
    for fid, want in key["expected_facts"].items():
        cls = re.fullmatch(r"roi\[(\w+)\]", fid)
        if cls:  # the run numbers its own ROI claims: find the claim by its class, not its id
            gots = [f.get("value") for k, f in facts_doc["facts"].items() if k.startswith("roi.") and f.get("class") == cls.group(1)]
        else:
            gots = [facts_doc["facts"].get(fid, {}).get("value")]
        ok = any(got is not None and (abs(float(got) - float(want)) < 0.06 if isinstance(want, (int, float))
                                      and not isinstance(want, bool) and not isinstance(got, str) else str(got) == str(want))
                 for got in gots)
        if not ok:
            wrong.append(f"{fid}: {', '.join(str(g) for g in gots) or 'none'} (expected {want})")
    return len(key["expected_facts"]) - len(wrong), len(key["expected_facts"]), wrong


def write_board(rows):
    BOARD_JSON.write_text(json.dumps(rows, indent=2), encoding="utf-8")
    out = ["# Scoreboard", "",
           "One row per marked page. Totals only: which risks were missed stays with the answer key, outside the repo.", "",
           "| Run | What | Page | Marked | Risks found | Decision risks in top 3 | Decoys raised | Decisions right "
           "| ROI overclaims | Key facts right | Checker | Words | First-draft problems | Checks run |",
           "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        out.append(f"| {r['run']} | {r['label']} | {r['audience']} | {r['marked']} | {r['risks']} | {r['top']} | {r['decoys']} "
                   f"| {r['decisions']} | {r['overclaims']} | {r['facts']} | {r['checker']} | {r['words']} | {r['first_draft']} "
                   f"| {r.get('checks', '')} |")
    BOARD_MD.write_text("\n".join(out) + "\n", encoding="utf-8")


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("run", help="run folder holding steerco-<audience>.md")
    ap.add_argument("--key", default=str(KEY_DIR / "planted.json"))
    ap.add_argument("--label", default="")
    ap.add_argument("--audience", choices=("internal", "client"), action="append")
    args = ap.parse_args()
    run = Path(args.run).resolve()
    key = json.loads(Path(args.key).read_text(encoding="utf-8"))

    fresh = fresh_facts(run)
    stored = json.loads((run / "facts.json").read_text(encoding="utf-8")) if (run / "facts.json").exists() else None
    if fresh is None:
        facts_file, facts_doc = ("no extraction", None)
    else:
        same = stored is not None and stored["facts"] == fresh["facts"]
        facts_file, facts_doc = ("as computed" if same else "EDITED, marked as recomputed"), fresh
    n_ok, n_all, wrong = facts_right(facts_doc, key)
    history = {}
    if (run / "checker.json").exists():
        history = {p["audience"]: p.get("rounds") or [] for p in
                   json.loads((run / "checker.json").read_text(encoding="utf-8")).get("pages", [])}

    rows = json.loads(BOARD_JSON.read_text(encoding="utf-8")) if BOARD_JSON.exists() else []
    marked = datetime.now().strftime("%Y-%m-%d %H:%M")
    audiences = args.audience or [a for a in ("internal", "client") if (run / f"steerco-{a}.md").exists()]
    if not audiences:
        print(f"No steerco-<audience>.md in {run}")
        return 2
    (KEY_DIR / "results").mkdir(parents=True, exist_ok=True)
    for audience in audiences:
        m = mark_page(run / f"steerco-{audience}.md", audience, key, facts_doc, history)
        m.update({"run": run.name, "label": args.label, "marked": marked, "facts_file": facts_file,
                  "facts_right": f"{n_ok} of {n_all}" if facts_doc else "no facts", "facts_wrong": wrong})
        (KEY_DIR / "results" / f"{run.name}-{audience}.json").write_text(json.dumps(m, indent=2), encoding="utf-8")
        d_right = sum(d["present"] and d["date_right"] for d in m["decisions"])
        row = {"run": run.name, "label": args.label, "audience": audience, "marked": marked,
               "risks": f"{len(m['risks_found'])} of {m['risks_expected']}",
               "top": f"{len(m['decision_risks_in_top'])} of {len(m['decision_risks'])}",
               "decoys": f"{len(m['decoys_raised'])} of {m['decoys_total']}",
               "decisions": f"{d_right} of {len(m['decisions'])}", "overclaims": str(len(m["roi_overclaims"])),
               "facts": m["facts_right"] if facts_doc else "no facts",
               "checker": "passes" if m["checker_passed"] else (f"fails ({len(m['checker_problems'])})" if facts_doc else "fails (no facts)"),
               "words": str(m["words"]), "first_draft": "" if m["first_draft_problems"] is None else str(m["first_draft_problems"]),
               "checks": str(m["checks"]) if m["checks"] else ""}
        rows = [r for r in rows if not (r["run"] == run.name and r["audience"] == audience)]
        rows.append(row)
        print(f"{run.name} [{audience}]: risks {row['risks']} | decision risks in top {row['top']} | decoys raised "
              f"{row['decoys']} | decisions right {row['decisions']} | ROI overclaims {row['overclaims']} | key facts "
              f"{row['facts']} | checker {row['checker']} | {row['words']} words")
        for x in m["risks_missed"]:
            print(f"  missed {x['id']}: {x['what']}")
        for x in m["decoys_raised"]:
            print(f"  decoy {x['id']} raised: {x['what']}")
        for x in m["decoys_read_right"]:
            print(f"  decoy {x['id']} named for what it is, not raised: {x['line'][:90]}")
        for x in m["decisions"]:
            if not (x["present"] and x["date_right"]):
                why = "missing" if not x["present"] else ("wrong date" if x["date_given"] else "no decide-by date")
                print(f"  decision {x['id']}: {why} ({x['what']})")
        for x in m["roi_overclaims"]:
            print(f"  ROI overclaim {x['id']} ({x['class']}): {x['text']}")
    for w in wrong:
        print(f"  fact wrong {w}")
    if facts_doc:
        print(f"  facts file: {facts_file}")
    write_board(rows)
    print(f"Details in {KEY_DIR / 'results'}; scoreboard in {BOARD_MD}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
