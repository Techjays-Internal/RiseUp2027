#!/usr/bin/env python3
"""Turn a reviewed skill output into patterns.json for the dashboard.
Reads the pattern cards in output.md, applies the PM decisions in review_decisions.csv,
and adds the phase of every evidence record from records.csv.
Usage: python3 make_patterns_json.py output.md review_decisions.csv records.csv projects.csv patterns.json
"""
import csv, json, re, sys

ID = re.compile(r"[A-Z]{3}-R-\d{3}")
QUOTE = re.compile(r'"([^"\n]{3,})"\s*\(([A-Z]{3}-R-\d{3})\)')
FIELDS = {"What it is": "what", "Evidence": "evidence", "In their words": "quotes",
          "Early signal": "early", "Differentiator check": "diff", "Counter-evidence": "counter",
          "What a new PM can check in weeks 1 to 4": "check", "Check": "check"}

# Extra evidence the PM added in review (row number -> project -> IDs, quote)
PM_ADDITIONS = {"17": {"TOY": ["TOY-R-024"], "quote": ("Rollback rehearsed twice before region 3 cutover.", "TOY-R-024")}}
PM_WHAT = {  # approved by the PM on 2026-12-17 (the skill run left these fields empty or the PM reworded them)
    "7": "In Design, run a short, time-boxed test of the part the team is least sure about, or agree the interface contract with other teams before building. Decide a fallback in case the test fails.",
    "17": "During an incident, one person runs the call while everyone else works. Write a no-fault review within 48 hours, and rehearse the rollback before cut-over (APL-R-025, APL-R-026, TOY-R-024).",
    "18": "Let any two developers approve a change, so reviews do not queue behind one person (APL-R-008).",
    "19": "Agree with testers that anything touching money is High (APL-R-017).",
    "20": "Name one owner for the joins between teams and systems, and hold joint defect triage (AVG-R-020, AVG-R-030).",
    "21": "Pair front-end and back-end developers on the same story to cut rework (AVG-R-007).",
    "22": "The same actions are copied from retro to retro (JUR-R-015, JUR-R-021).",
    "23": "Builds reach testers the evening before demos, sprint after sprint (JUR-R-010, JUR-R-016).",
    "24": "Weekends in a row near release, with small mistakes creeping in (JUR-R-028).",
    "25": "Ask the client to name one champion per user group to test early and help colleagues (TOY-R-004).",
    "26": "Move users in stages with a parallel run, so a struggling group can step back (TOY-R-003).",
    "27": "Long-time users with their own shortcuts ask why they must change (TOY-R-001, TOY-R-015).",
    "28": "Dates in many formats and duplicate records, with mapping taking longer than planned (TOY-R-014, TOY-R-023).",
}
PM_CHECK = {  # approved by the PM on 2026-12-17
    "18": "Are changes waiting days for one reviewer?",
    "19": "Is a severity guide written before the first defect triage?",
    "21": "Are both halves of a feature planned in the same sprint?",
    "22": "Give each retro action an owner and review it at the next retro.",
    "23": "Agree a fixed hand-over day for builds and check that it is kept.",
    "24": "Treat repeated weekend work as a risk to the release, and raise it.",
    "25": "Are champions named before the first demo?",
    "26": "Does each stage of the cut-over have a way back?",
    "27": "Watch real users early, and plan training after go-live as well as before (TOY-R-002, TOY-R-027).",
    "28": "Sample the legacy data in the first weeks and size the mapping work from it.",
}


# Terms the PM asked for, applied to Claude's prose (never to quotes)
TERMS = [("this play", "this winning play"), ("the play ", "the winning play "), ("this trap", "this early failure trap"),
         ("the scope trap", "the early failure trap on scope"), ("the trap ", "the early failure trap ")]


def tidy(text, renames):
    for a, b in renames.items():
        text = text.replace(f"*{a}*", f"*{b}*")
    for a, b in TERMS:
        text = text.replace(a, b)
    return text


def cap(t):
    t = (t or "").strip()
    return t[:1].upper() + t[1:] if t else t


EARLY = re.compile(r"first (?:hint|signal) ([A-Z]{3}-R-\d{3}) \(([^,;)]+)(?:[,;] ?([^)]*))?\)"
                   r"(?:, damage showed ([A-Z]{3}-R-\d{3}) \(([^,;)]+)(?:[,;] ?([^)]*))?\))?\.")
MORE = re.compile(r"In ([A-Z]{3}) the first hint was ([A-Z]{3}-R-\d{3}) \(([^)]+)\), (damage|with) ([^.]*?)\.")


def story(early, names):
    """Turn the skill's 'first hint ... damage showed ...' line into plain sentences. Keeps every ID."""
    if not early:
        return None
    m = EARLY.search(early)
    if not m:
        return cap(early)
    i1, ph1, n1, i2, ph2, n2 = m.groups()
    out = f"The first sign came in {ph1} ({names[i1[:3]]}, {i1})."
    if i2:
        out += f" The damage showed in {ph2}{': ' + n2 if n2 else ''} ({i2})."
    rest = early[m.end():].strip()
    verdict = re.search(r"\b(Not early|Early)\b[^.]*\.", rest)
    end = ""
    if verdict:
        end = " That counts as early." if verdict.group(1) == "Early" else f" The first sign came in {ph1}, after Design, so it is not counted as early."
        rest = (rest[:verdict.start()] + rest[verdict.end():]).strip()
    def more(x):
        proj, i, ph, word, tail = x.groups()
        if word == "with":
            return f"In {names[proj]}, the first sign came in {ph} ({i}), with {tail}."
        tail = re.sub(r"^([A-Z]{3}-R-\d{3}) \(([^)]+)\)", r"showed in \2 (\1)", tail)
        return f"In {names[proj]}, the first sign came in {ph} ({i}) and the damage {tail}."
    rest = MORE.sub(more, rest)
    return (out + end + (" " + rest if rest else "")).strip()


def diff_parts(diff, worst):
    """Split the differentiator line into a kind and any extra detail, dropping what the page already says."""
    if not diff:
        return None, ""
    if diff.lower().startswith("common practice"):
        return "common", ""
    if not diff.lower().startswith("passes"):
        return "other", cap(diff)
    x = re.sub(r"^Passes\.?\s*", "", diff, flags=re.I)
    x = re.sub(rf"\(not seen in {worst}\)\.?", "", x)
    x = re.sub(rf"Not seen in {worst}, the project[^.]*\.\s*", "", x)
    x = re.sub(rf"Not seen in {worst}, where ", f"In {worst}, ", x)
    x = re.sub(rf"Not seen in {worst}, which had ", f"{worst} had ", x)
    x = re.sub(rf"Not seen in {worst}\.\s*", "", x)
    return "passes", cap(x.strip())


PM_TEXT = {"Confirm": "Confirmed as drafted.", "Override (wording)": "Confirmed, with the wording changed for new readers."}


def cards(md):
    text = open(md, encoding="utf-8").read()
    body = text[text.index("## 3. Pattern cards"):text.index("## 5. Conflicts")]
    out = []
    for block in re.split(r"\n### ", body)[1:]:
        head, *lines = block.split("\n")
        if head.strip() in ("Strong", "Emerging") or not lines or "(" not in head:
            continue
        card = {"name": head[:head.rindex(" (")].strip()}
        for line in lines:
            m = re.match(r"- \*\*(.+?)(?: \([^)]*\))?:\*\* ?(.*)", line)
            if m and m.group(1) in FIELDS:
                card[FIELDS[m.group(1)]] = m.group(2).strip()
        out.append(card)
    return out


def main(md, dec, rec, proj, dst):
    phase = {r["record_id"]: r["phase"] for r in csv.DictReader(open(rec, newline="", encoding="utf-8"))}
    prows = list(csv.DictReader(open(proj, newline="", encoding="utf-8")))
    pids = [r["project_id"] for r in prows]
    names = {r["project_id"]: r["project_name"].replace("Project ", "") for r in prows}
    order = ["Discovery", "Design", "Build", "Test", "UAT", "Release", "Hypercare"]
    decisions = {r["pattern_in_output"]: r for r in csv.DictReader(open(dec, newline="", encoding="utf-8"))}
    renames = {k: v["final_name"] for k, v in decisions.items()}
    result = []
    for c in cards(md):
        for k in ("what", "early", "diff", "counter", "check"):
            if k in c:
                c[k] = tidy(c[k], renames)
        d = decisions[c["name"]]
        if d["decision"].startswith("Remove"):
            continue
        ev = {p: [] for p in pids}
        for i in ID.findall(c.get("evidence", "")):
            if i not in ev[i[:3]]:
                ev[i[:3]].append(i)
        quotes = [{"text": q, "id": i} for q, i in QUOTE.findall(c.get("quotes", ""))]
        add = PM_ADDITIONS.get(d["no"], {})
        for p, ids in add.items():
            if p != "quote":
                ev[p] += [i for i in ids if i not in ev[p]]
        if "quote" in add:
            quotes.append({"text": add["quote"][0], "id": add["quote"][1]})
        diff = c.get("diff") or ""
        if "**Counter-evidence:**" in diff:  # single-project cards put both on one line
            diff, counter = diff.split("**Counter-evidence:**", 1)
            c["diff"], c["counter"] = diff.strip(), counter.strip()
        seen = [p for p in pids if ev[p]]
        # Lesson phase: for a trap, the phase of its first signal; for a play, the earliest phase it was seen in
        first = ID.findall(c.get("early") or "")
        ids = [i for v in ev.values() for i in v if i in phase]
        if "trap" in d["final_type"] and first and first[0] in phase:
            lesson_phase = phase[first[0]]
        else:
            lesson_phase = min((phase[i] for i in ids), key=order.index)
        result.append({
            "no": int(d["no"]), "name": d["final_name"], "type": d["final_type"], "label": d["final_label"],
            "seen_in": len(seen), "of": len(pids), "evidence": ev,
            "phase": lesson_phase,
            "phases": sorted({phase[i] for p in ev.values() for i in p if i in phase}),
            "what": PM_WHAT.get(d["no"], c.get("what", "")), "quotes": quotes,
            "early": c.get("early") if "trap" in d["final_type"] else None,
            "early_story": story(c.get("early"), names) if "trap" in d["final_type"] else None,
            "diff": cap(c.get("diff")) if "play" in d["final_type"].lower() else None,
            "counter": cap(c.get("counter", "")),
            "pm_text": PM_TEXT.get(d["decision"]) or ("Changed by the PM. " + cap(d["pm_note"])), "check": PM_CHECK.get(d["no"], c.get("check", "")),
            "pm_decision": d["decision"], "pm_note": d["pm_note"],
        })
    result.sort(key=lambda x: x["no"])
    slip = {}
    for r in prows:
        try:
            from datetime import date
            slip[r["project_id"]] = (date.fromisoformat(r["actual_golive"]) - date.fromisoformat(r["planned_golive"])).days
        except ValueError:
            pass
    worst = max(slip, key=slip.get) if len(slip) >= 3 else None
    for x in result:
        x["diff_kind"], x["diff_extra"] = diff_parts(x["diff"], worst)
    json.dump({"projects": pids, "project_names": names, "worst": worst, "patterns": result}, open(dst, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    print(f"{len(result)} patterns written to {dst}")
    for x in result:
        print(f"  {x['no']:>2} {x['phase']:<10} {x['label']:<22} {x['type']:<36} seen {x['seen_in']}/{x['of']} quotes {len(x['quotes'])} {x['name']}")


if __name__ == "__main__":
    if len(sys.argv) != 6:
        sys.exit(__doc__)
    main(*sys.argv[1:])
