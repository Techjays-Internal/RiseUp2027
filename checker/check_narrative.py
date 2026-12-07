#!/usr/bin/env python3
"""Feedback sensor 3: check each SteerCo page before anyone reads it.

A page is runs/<run>/steerco-<audience>.md (audience: internal or client), written from facts.json and the pack.
It fails when it has
  - a missing or empty section: Headline, Risks that need you, Also watching, ROI so far, Decisions needed,
    What we are doing
  - a sentence, list item or table row that states a number or a date and cites nothing
  - a number that is in none of the sources its sentence cites, or a number written in words
  - a citation that does not resolve, or a data file cited instead of the fact computed from it
  - a quote that is not word for word in a source its sentence cites
  - a headline that does not cite [K:status.overall], or calls the status anything but the computed one,
    or says "on track" when the status is not Green
  - more than 3 risks, a risk without a computed fact, or a risk not traced to the update it came from
  - more than 4 lines under Also watching, or one with no citation
  - an ROI line that does not say its class (measured, promised or estimate), or that writes a promise or an
    estimate as a result ("saved", "cut", "achieved" and the like)
  - a decision without options A) and B), a recommendation, a decide-by date citing its
    [K:decision.<d>.decide_by] fact, the cost of waiting with its fact, or who decides (by name)
  - a decision missing for the audience: internal needs d1, d2 and d3; client needs d1 and d2
  - for the client page: internal cost words (margin, burn, absorb, profit) or Orbitline's team cost facts
  - a word from jargon.txt, an em or en dash, a "$" sign or "K" shorthand for money
  - more than MAX_WORDS words (title, headings and citations not counted)

Usage
  python checker/check_narrative.py runs/run-01                 every steerco-*.md in the run
  python checker/check_narrative.py runs/run-01 --audience client

Writes runs/<run>/checker.json (one entry per page, with the problem count of every check so far) and exits 1
when any page it checked fails.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from sources import numbers_in, ref_text, split_ref, squash  # noqa: E402

SECTIONS = ["Headline", "Risks that need you", "Also watching", "ROI so far", "Decisions needed", "What we are doing"]
MAX_WORDS = 450
MAX_RISKS = 3
MAX_WATCH = 4
REQUIRED_DECISIONS = {"internal": ["d1", "d2", "d3"], "client": ["d1", "d2"]}
AUDIENCES = ("internal", "client")

CANDIDATE_RE = re.compile(r"\[[A-Z]:[^\]]*\]")
VALID_REF_RE = re.compile(r"\[(?P<kind>[PSRMHTDK]):(?P<body>[^\]\s]+)\]")
LEAD_CITES_RE = re.compile(r"^(?:\s*\[[A-Z]:[^\]]*\])+")
SENTENCE_END_RE = re.compile(r"(?:(?<=[.!?])|(?<=[.!?][\"']))\s+(?=[A-Z\"\[*])")
QUOTE_RE = re.compile(r'"([^"\n]+)"')
LIST_MARK_RE = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+")
TABLE_SEP_RE = re.compile(r"^\|?\s*:?-{3,}")
COMMENT_RE = re.compile(r"<!--.*?-->", re.S)
HEADING_RE = re.compile(r"^##\s+(.+?)\s*$")
NUMBER_WORD_RE = re.compile(
    r"\b(two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|"
    r"eighteen|nineteen|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|hundred|thousand|million|billion|dozen)\b",
    re.I)
DASH_RE = re.compile("[" + chr(0x2013) + chr(0x2014) + "]")
SHORTHAND_RE = re.compile(r"\d\s?(?:[kK]|mn|bn)\b")
STATUS_RE = re.compile(r"\b(green|amber|red)\b", re.I)
CLASS_RE = {"Measured": re.compile(r"\bmeasured\b", re.I),
            "Promised": re.compile(r"\b(promise[sd]?|commit(?:ted|ment|s)?|target)\b", re.I),
            "Estimated": re.compile(r"\bestimate[sd]?\b", re.I)}
ACHIEVED_RE = re.compile(r"\b(achieved|delivered|saved|saving|cut|reduced|lowered|improved|gained|reali[sz]ed|dropped|"
                         r"has fallen|have fallen|is down|are down)\b", re.I)
CLIENT_BANNED_RE = re.compile(r"\b(margin|burn|absorb\w*|profit\w*|internal cost\w*)\b", re.I)
COST_RE = re.compile(r"\b(cost\w*|each week|every week|each day|every day|delay\w*|wait\w*|later)\b", re.I)


def load_jargon() -> list[re.Pattern]:
    path = ROOT / "jargon.txt"
    words = [w.strip() for w in path.read_text(encoding="utf-8").splitlines() if w.strip() and not w.startswith("#")]
    return [re.compile(rf"(?<![\w-]){re.escape(w)}(?![\w-])", re.I) for w in words]


def norm_head(text: str) -> str:
    return re.sub(r"[^a-z ]", "", text.lower()).strip()


def norm_quote(text: str) -> str:
    return squash(text).lower().strip(" .,;:!?'")


def short(text: str, n: int = 70) -> str:
    text = squash(text)
    return text if len(text) <= n else text[: n - 3] + "..."


def fmt(numbers) -> str:
    def one(n: Decimal) -> str:
        return str(n) if 1900 <= n <= 2100 and n == n.to_integral_value() else f"{n:,}"
    return ", ".join(one(n) for n in sorted(numbers))


def units(line: str) -> list[str]:
    """What one citation has to cover: a whole table row, or else one sentence (with the citations after it)."""
    if line.startswith("|"):
        return [line]
    quoted = [m.span() for m in QUOTE_RE.finditer(line)]
    parts, start = [], 0
    for m in SENTENCE_END_RE.finditer(line):
        if not any(a < m.start() < b for a, b in quoted):
            parts.append(line[start:m.start()])
            start = m.end()
    parts.append(line[start:])
    out = []
    for part in parts:
        lead = LEAD_CITES_RE.match(part)
        if lead and out:
            out[-1] += " " + lead.group(0).strip()
            part = part[lead.end():]
        if part.strip():
            out.append(part.strip())
    return out


def word_count(text: str) -> int:
    lines = [ln for ln in COMMENT_RE.sub(" ", text).splitlines() if not ln.lstrip().startswith("#")]
    body = CANDIDATE_RE.sub(" ", "\n".join(lines))
    body = re.sub(r"^\s*\|?\s*:?-{3,}.*$", " ", body, flags=re.M)
    return len(re.findall(r"[A-Za-z0-9][\w'.,%/:-]*", body))


def resolve(ref: str, facts: dict):
    """(text, numbers, problem) for one citation."""
    kind, path, anchor = split_ref(ref)
    if kind == "K":
        f = facts.get(path)
        if not f:
            return None, None, f"[{ref}] is not a fact in facts.json"
        return f"{f['label']}: {f['display']}", {Decimal(str(n)) for n in f["numbers"]}, None
    if kind == "D":
        return None, None, f"[{ref}] cites a data file; cite the fact computed from it ([K:...]) instead"
    text = ref_text(ref)
    if not text:
        return None, None, f"[{ref}] does not resolve to a clause, standup line, report section, message, minutes or ticket"
    return text, numbers_in(text, k_suffix=True), None


def check_page(path: Path, audience: str, facts_doc: dict) -> dict:
    facts = facts_doc["facts"]
    status = facts.get("status.overall", {}).get("value")
    jargon = load_jargon()
    problems, warnings = [], []
    raw = path.read_text(encoding="utf-8")
    text = COMMENT_RE.sub(lambda m: "\n" * m.group().count("\n"), raw)
    lines = text.splitlines()

    found, items = {}, {}
    section = None
    jargon_hits = 0
    for i, line in enumerate(lines, start=1):
        s = line.strip()
        head = HEADING_RE.match(s)
        if head:
            h = norm_head(head.group(1))
            section = next((name for name in SECTIONS if h.startswith(norm_head(name))), head.group(1))
            found.setdefault(section, i)
            continue
        if not s or s.startswith("#") or TABLE_SEP_RE.match(s):
            continue
        items.setdefault(section, []).append((i, s))

        body = CANDIDATE_RE.sub(" ", s)
        flat_line = LIST_MARK_RE.sub("", squash(body))
        if DASH_RE.search(body):
            problems.append(f"line {i}: em or en dash; use a comma, colon or full stop")
        if "$" in body:
            problems.append(f"line {i}: write money as USD 1,234, not with $")
        if SHORTHAND_RE.search(flat_line):
            problems.append(f"line {i}: write money in full (USD 9,020), not as K, mn or bn")
        plain_line = QUOTE_RE.sub(" ", flat_line)
        if re.search(r"\bYF-\d+", plain_line):
            jargon_hits += 1
            problems.append(f"line {i}: a ticket number in the text; say what the work is (the citation can carry the ticket)")
        for rx in jargon:
            m = rx.search(plain_line)
            if m:
                jargon_hits += 1
                problems.append(f'line {i}: "{m.group(0)}" is engineering jargon; say what it means for the business')
        if audience == "client":
            for m in CLIENT_BANNED_RE.finditer(plain_line):
                problems.append(f'line {i}: "{m.group(0)}" is an internal cost word; leave it out of the client page')
        if flat_line.count('"') % 2:
            warnings.append(f"line {i}: a quote mark is not closed on this line")

    cited_in = {}
    for sec, lines_in in items.items():
        for i, s in lines_in:
            for unit in units(LIST_MARK_RE.sub("", squash(s))):
                refs = []
                for c in CANDIDATE_RE.findall(unit):
                    if VALID_REF_RE.fullmatch(c):
                        refs.append(c[1:-1])
                    else:
                        problems.append(f"line {i}: {c} is not a valid citation; one per pair of brackets, like [K:schedule.slack_days]")
                texts, allowed = [], set()
                for ref in refs:
                    t, nums, err = resolve(ref, facts)
                    if err:
                        problems.append(f"line {i}: {err}")
                        continue
                    texts.append(t)
                    allowed |= nums
                    cited_in.setdefault(sec, []).append(ref)
                    if audience == "client" and ref.startswith(("K:delivery.", "K:decision.d1.cost_per_week")):
                        problems.append(f"line {i}: [{ref}] is Orbitline's own team cost; leave it out of the client page")
                flat = squash(CANDIDATE_RE.sub(" ", unit))
                hay = [norm_quote(t) for t in texts]
                for q in QUOTE_RE.findall(flat):
                    if not refs:
                        problems.append(f'line {i}: quote "{short(q)}" cites no source')
                        continue
                    pieces = [norm_quote(p) for p in re.split(r"\.\.\.", q) if norm_quote(p)]
                    if texts and not all(any(p in h for h in hay) for p in pieces):
                        problems.append(f'line {i}: quote "{short(q)}" is not word for word in {", ".join(refs)}')
                plain = QUOTE_RE.sub(" ", flat)
                for w in sorted({m.group(0).lower() for m in NUMBER_WORD_RE.finditer(plain)}):
                    problems.append(f'line {i}: "{w}" is a number in words; write it in digits and cite where it comes from')
                nums = numbers_in(plain)
                if nums and not refs:
                    problems.append(f'line {i}: "{short(plain, 50)}" states {fmt(nums)} but cites nothing')
                elif nums and texts:
                    missing = nums - allowed
                    if missing:
                        problems.append(f"line {i}: {fmt(missing)} is not in {', '.join(refs)}; use the number exactly as "
                                        f"a cited source gives it, or cite the source that has it")
                # ROI wording follows the class the code gave the claim
                for ref in refs:
                    kind, fid, _ = split_ref(ref)
                    cls = facts.get(fid, {}).get("class") if kind == "K" else None
                    if not cls:
                        continue
                    if not CLASS_RE[cls].search(plain):
                        word = {"Measured": "measured", "Promised": "promised (or committed, target)", "Estimated": "estimate"}[cls]
                        problems.append(f'line {i}: [{ref}] is {cls}; say so in the sentence ("{word}")')
                    if cls != "Measured":
                        m = ACHIEVED_RE.search(plain)
                        if m:
                            problems.append(f'line {i}: "{m.group(0)}" writes a {cls.lower()} figure as a result; it has not happened yet')

    for name in SECTIONS:
        if name not in found:
            problems.append(f'section "## {name}" is missing')
        elif not items.get(name):
            problems.append(f'section "## {name}" is empty')

    # headline: the computed status, and no other
    head_text = " ".join(s for _, s in items.get("Headline", []))
    head_plain = CANDIDATE_RE.sub(" ", head_text)
    if "Headline" in found:
        if "K:status.overall" not in cited_in.get("Headline", []):
            problems.append('"Headline" does not cite the computed status [K:status.overall]')
        words = {w.lower() for w in STATUS_RE.findall(head_plain)}
        if status and status.lower() not in words:
            problems.append(f'"Headline" does not say the computed status, {status}')
        if words - {(status or "").lower()} and "K:status.last_reported" not in cited_in.get("Headline", []):
            problems.append(f'"Headline" calls the status {", ".join(sorted(words))}; the computed status is {status} '
                            f'(cite [K:status.last_reported] when contrasting it with what was reported before)')
        if status != "Green" and re.search(r"\bon track\b", head_plain, re.I):
            problems.append(f'"Headline" says "on track" but the computed status is {status}')

    def list_items(sec):
        return [(i, s) for i, s in items.get(sec, []) if LIST_MARK_RE.match(s)]

    risks = list_items("Risks that need you")
    if len(risks) > MAX_RISKS:
        problems.append(f'"Risks that need you" has {len(risks)} risks; keep the {MAX_RISKS} that need leadership, move the rest to "Also watching"')
    for i, s in risks:
        refs = [c[1:-1] for c in CANDIDATE_RE.findall(s) if VALID_REF_RE.fullmatch(c)]
        if not any(r.startswith("K:") for r in refs):
            problems.append(f"line {i}: a risk needs a computed fact [K:...] that sizes it")
        if not any(r[0] in "PSRMHT" for r in refs):
            problems.append(f"line {i}: a risk needs the update it was buried in (a standup, report, mail, minutes, ticket or SOW citation)")
    watch = list_items("Also watching")
    if len(watch) > MAX_WATCH:
        problems.append(f'"Also watching" has {len(watch)} lines; keep it to {MAX_WATCH}')
    for i, s in watch:
        if not CANDIDATE_RE.search(s):
            problems.append(f"line {i}: every line under Also watching cites where it comes from")

    # decisions
    covered = set()
    for i, s in list_items("Decisions needed"):
        refs = [c[1:-1] for c in CANDIDATE_RE.findall(s) if VALID_REF_RE.fullmatch(c)]
        plain = CANDIDATE_RE.sub(" ", s)
        ids = sorted({m.group(1) for r in refs for m in [re.match(r"K:decision\.(d\d)\.decide_by$", r)] if m})
        if not ids:
            problems.append(f"line {i}: a decision cites its decide-by date [K:decision.<d>.decide_by]")
        covered |= set(ids)
        if not (re.search(r"\bA\)", plain) and re.search(r"\bB\)", plain)):
            problems.append(f"line {i}: a decision gives at least two options, written A) and B)")
        if not re.search(r"\brecommend", plain, re.I):
            problems.append(f"line {i}: a decision says what we recommend")
        if not re.search(r"\bdecide by\b", plain, re.I):
            problems.append(f'line {i}: a decision says "Decide by" and the date')
        if not re.search(r"\bwho decides\b", plain, re.I):
            problems.append(f'line {i}: a decision says "Who decides" and names them')
        for d in ids:
            who = facts.get(f"decision.{d}.who", {}).get("value")
            if who and who.split(",")[0] not in plain:
                problems.append(f"line {i}: decision {d} must be made by {who}; name them under Who decides")
        others = [r for r in refs if r.startswith("K:") and not re.match(r"K:decision\.d\d\.(decide_by|who)$", r)]
        if not (COST_RE.search(plain) and others):
            problems.append(f"line {i}: a decision says the cost of waiting and cites the fact behind it")
    if "Decisions needed" in found:
        for d in REQUIRED_DECISIONS[audience]:
            if f"decision.{d}.decide_by" in facts and d not in covered:
                problems.append(f"decision {d} is missing: {facts[f'decision.{d}.decide_by']['label']}")

    words = word_count(text)
    if words > MAX_WORDS:
        problems.append(f"{words} words; keep the page to {MAX_WORDS} words or less (title, headings and citations not counted)")

    return {"audience": audience, "file": path.name, "passed": not problems, "problems": problems, "warnings": warnings,
            "words": words, "jargon_hits": jargon_hits}


def check_run(run: Path, audiences=None, facts_doc: dict | None = None) -> list[dict]:
    """Check the pages of a run without writing anything; used by this script, approve.py and the eval."""
    if facts_doc is None:
        facts_doc = json.loads((run / "facts.json").read_text(encoding="utf-8"))
    results = []
    for audience in audiences or AUDIENCES:
        path = run / f"steerco-{audience}.md"
        if not path.exists():
            if audiences:
                results.append({"audience": audience, "file": path.name, "passed": False,
                                "problems": [f"{path.name} is missing"], "warnings": [], "words": 0, "jargon_hits": 0})
            continue
        results.append(check_page(path, audience, facts_doc))
    return results


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("run", help="run folder holding facts.json and steerco-<audience>.md")
    ap.add_argument("--audience", choices=AUDIENCES, action="append", help="check only this page (repeatable)")
    args = ap.parse_args()
    run = Path(args.run)
    if not (run / "facts.json").exists():
        print(f"No facts.json in {run}: run engine/compute.py first")
        return 2
    results = check_run(run, args.audience)
    if not results:
        print(f"No steerco-<audience>.md in {run}")
        return 2
    report = run / "checker.json"
    old = json.loads(report.read_text(encoding="utf-8")) if report.exists() else {"pages": []}
    previous = {p["audience"]: p for p in old.get("pages", [])}
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M")
    for r in results:
        r["rounds"] = previous.get(r["audience"], {}).get("rounds", []) + [len(r["problems"])]
        r["checked"] = stamp
        previous[r["audience"]] = r
    report.write_text(json.dumps({"pages": list(previous.values())}, indent=2), encoding="utf-8")

    failing = 0
    for r in results:
        state = "passed" if r["passed"] else f"FAILED, {len(r['problems'])} problem(s)"
        print(f"{r['file']}: {state} | {r['words']} words | check {len(r['rounds'])}")
        for p in r["problems"]:
            print(f"  problem  {p}")
        for w in r["warnings"]:
            print(f"  warning  {w}")
        failing += not r["passed"]
    if failing:
        print(f"PAGE CHECK FAILED: {failing} of {len(results)} page(s) failing")
        return 1
    print(f"PAGE CHECK PASSED: {len(results)} page(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
