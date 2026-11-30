"""Prove each code check works, with no model involved. Instant.

  python evals/check_guards.py

Each line feeds the desk a hand-written report that breaks one rule and confirms the desk
rejects it. The last line switches the checks off and confirms the same bad report is then
accepted, which shows the check is what stops it.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from evals.run_evals import corpus_for  # noqa: E402
from storycheck import desk as desk_mod, graph_agent  # noqa: E402
from storycheck.desk import Desk, figure_time, same_source  # noqa: E402
from storycheck.news import iso, page_times  # noqa: E402
from storycheck.news import Corpus  # noqa: E402
from storycheck.env import ROOT  # noqa: E402

CASES = {c["id"]: c for c in json.loads((ROOT / "evals" / "cases.json").read_text(encoding="utf-8"))["cases"]}


def desk_for(case_id: str, searches: int = 1, read: bool = True) -> tuple[Desk, list[str]]:
    case = CASES[case_id]
    d = Desk(corpus_for(case, None), case["topic"])
    words = case["topic"]
    for n in range(searches):
        d.search_coverage(words if n == 0 else " ".join(words.split()[:2]) + " latest")
    ids = sorted(d.found)
    if read:
        for i in ids:
            d.read_article(i)
    return d, ids


def claim(text, *evidence):
    return {"claim": text, "evidence": [{"article_id": i, "quote": q} for i, q in evidence]}


def main() -> None:
    results = []

    def check(name: str, got: dict, want_accepted: bool, must_say: str = ""):
        errs = " | ".join(got.get("errors", []))
        ok = got.get("accepted") is want_accepted and (must_say in errs)
        results.append(ok)
        print(f"{'PASS' if ok else 'FAIL'}  {name}" + ("" if ok else f"   got: {got}"))

    A_Q = "2,000 people were evacuated from the low-lying Southgate district"
    B_Q = "20,000 people were evacuated from the Southgate district"

    d, (a, b) = desk_for("s03_numbers_conflict", searches=2)
    check("a correct report is accepted",
          d.finish("ok", "s", [claim("The river reached 6.1 metres.", (a, "Water levels peaked at 6.1 metres"),
                                     (b, "The river reached 6.1 metres"))],
                   [{"issue": "people evacuated", "versions": [
                       {"value": "2,000", "article_id": a, "quote": A_Q, "place": "Southgate", "period": "Sunday"},
                       {"value": "20,000", "article_id": b, "quote": B_Q, "place": "Southgate", "period": "Sunday"}]}]),
          True)
    d, (a, b) = desk_for("s03_numbers_conflict")
    check("a made-up quote is rejected",
          d.finish("ok", "s", [claim("The mayor resigned.", (a, "the mayor resigned on Sunday evening"))], []),
          False, "does not appear word for word")
    d, (a, b) = desk_for("s03_numbers_conflict")
    check("a quote credited to the wrong article is rejected",
          d.finish("ok", "s", [claim("20,000 evacuated.", (a, B_Q))], []), False, "does not appear word for word")
    d, ids = desk_for("s03_numbers_conflict", read=False)
    check("citing an article that was never read is rejected",
          d.finish("ok", "s", [claim("2,000 evacuated.", (ids[0], A_Q))], []), False, "never read")
    d, (a, b) = desk_for("s03_numbers_conflict")
    check("a conflict whose two versions come from one article is rejected",
          d.finish("ok", "s", [claim("Evacuation.", (a, A_Q))],
                   [{"issue": "x", "versions": [{"value": "2,000", "article_id": a, "quote": A_Q},
                                                {"value": "6.1", "article_id": a, "quote": "Water levels peaked at 6.1 metres"}]}]),
          False, "same source")

    WIRE_Q = "Engineers estimate repairs will take six weeks"
    d, (a, b) = desk_for("s01_same_wire_report", searches=2)
    check("two outlets printing one wire report cannot be status ok",
          d.finish("ok", "s", [claim("Repairs take six weeks.", (a, WIRE_Q), (b, WIRE_Q))], []),
          False, "two independent sources")
    d, (a, b) = desk_for("s01_same_wire_report", searches=2)
    got = d.finish("single_source", "s", [claim("Repairs take six weeks.", (a, WIRE_Q), (b, WIRE_Q))], [])
    ok = got.get("accepted") and len(d.report["agreed"]) == 0 and len(d.report["single_source"]) == 1
    results.append(bool(ok))
    print(f"{'PASS' if ok else 'FAIL'}  a claim backed only by one wire report is listed single-source, not agreed")

    LIB_Q = "Twelve fire engines attended"
    d, (a, b) = desk_for("s02_copied_wording_no_credit", searches=2)
    check("copied wording without a wire credit still counts as one source",
          d.finish("ok", "s", [claim("Twelve engines.", (a, LIB_Q), (b, LIB_Q))], []), False, "two independent sources")

    d, (a, b) = desk_for("s01_same_wire_report", searches=1)
    check("single_source is rejected until a second search was tried",
          d.finish("single_source", "s", [claim("Repairs take six weeks.", (a, WIRE_Q))], []), False, "search again")
    d, _ = desk_for("s03_numbers_conflict", searches=1, read=False)
    check("no_coverage is rejected after only one search",
          d.finish("no_coverage", "s", [], []), False, "search again")

    # ---- rules added 2026-12-04 after the Kyiv run -------------------------------------------
    CL = lambda a, b: [claim("The river reached 6.1 metres.", (a, "Water levels peaked at 6.1 metres"),  # noqa: E731
                             (b, "The river reached 6.1 metres"))]

    def versions(a, b, place_a="Southgate", place_b="Southgate", na=2000, nb=20000):
        return [{"issue": "people evacuated", "versions": [
            {"value": "2,000", "article_id": a, "quote": A_Q, "number": na, "place": place_a, "period": "Sunday"},
            {"value": "20,000", "article_id": b, "quote": B_Q, "number": nb, "place": place_b, "period": "Sunday"}]}]

    def shape(name, d, got, **want):
        r = d.report or {}
        ok = bool(got.get("accepted")) and all(len(r.get(k, [])) == n for k, n in want.items())
        results.append(ok)
        print(f"{'PASS' if ok else 'FAIL'}  {name}" + ("" if ok else f"   got: {got} "
              f"{ {k: len(r.get(k, [])) for k in want} }"))

    d, (a, b) = desk_for("s03_numbers_conflict", searches=1)
    check("a report after only one search is rejected", d.finish("ok", "s", CL(a, b), versions(a, b)),
          False, "search again")
    d, (a, b) = desk_for("s03_numbers_conflict", searches=2)
    bare = [{"issue": "people evacuated", "versions": [{"value": "2,000", "article_id": a, "quote": A_Q},
                                                        {"value": "20,000", "article_id": b, "quote": B_Q}]}]
    check("a conflict figure that does not say what it counts is rejected",
          d.finish("ok", "s", CL(a, b), bare), False, "a place and a period")
    d, (a, b) = desk_for("s03_numbers_conflict", searches=2)
    shape("same place and period, no publish times: listed as a conflict", d,
          d.finish("ok", "s", CL(a, b), versions(a, b)), conflicts=1, possible_updates=0, different_measures=0)
    d, (a, b) = desk_for("s03_numbers_conflict", searches=2)
    shape("different places: listed as different measures, not as a conflict", d,
          d.finish("ok", "s", CL(a, b), versions(a, b, "Southgate", "Southgate and nearby districts")),
          conflicts=0, possible_updates=0, different_measures=1)
    OLD, NEW = "Sun, 01 Nov 2026 08:00:00 GMT", "Sun, 01 Nov 2026 19:00:00 GMT"
    d, (a, b) = desk_for("s03_numbers_conflict", searches=2)
    d.read[a]["published"], d.read[b]["published"] = OLD, NEW
    shape("higher figure in the newer article: listed as possibly an update", d,
          d.finish("ok", "s", CL(a, b), versions(a, b)), conflicts=0, possible_updates=1, different_measures=0)
    d, (a, b) = desk_for("s03_numbers_conflict", searches=2)
    d.read[a]["published"], d.read[b]["published"] = NEW, OLD
    shape("MUTATION: higher figure in the OLDER article stays a conflict", d,
          d.finish("ok", "s", CL(a, b), versions(a, b)), conflicts=1, possible_updates=0, different_measures=0)
    d, (a, b) = desk_for("s03_numbers_conflict", searches=2)
    d.read[a]["published"], d.read[b]["published"] = OLD, NEW
    shape("a figure the quote does not state is not trusted: stays a conflict", d,
          d.finish("ok", "s", CL(a, b), versions(a, b, na=500)), conflicts=1, possible_updates=0, different_measures=0)
    d, (a, b) = desk_for("s03_numbers_conflict", searches=2)
    got = d.finish("ok", "s", [claim("2,000 people were evacuated.", (a, A_Q))], [])
    note = (d.report or {"single_source": [{}]})["single_source"][0].get("regional_note", "")
    ok = bool(got.get("accepted")) and d.report["read_not_cited"] == [b] and "not cited" in note and "not found" not in note
    results.append(ok)
    print(f"{'PASS' if ok else 'FAIL'}  an article read but never quoted is listed, and no region is called 'not found'"
          + ("" if ok else f"   got: {got} note={note!r}"))

    # ---- time rules, on the real Kyiv articles in the saved set (feed times as stored) --------
    #   fox-04b5d      2 Dec 22:14    abc-44b44   3 Dec 15:17    thehindu-0658a  3 Dec 16:20
    #   guardian-f520a 3 Dec 19:15    bbc-7dac2   3 Dec 22:21
    Q = {"fox10": ("fox-04b5d", "Russian drone attacks killed at least 10 people", 10),
         "abc5": ("abc-44b44", "killed five people on Thursday", 5),
         "hindu4": ("thehindu-0658a", "killed four people and wounded 12 others on Thursday", 4),
         "guardian4": ("guardian-f520a", "killing four and injuring 26", 4),
         "guardian8": ("guardian-f520a", "Eight people were reported killed in Kyiv on Wednesday", 8),
         "bbc5": ("bbc-7dac2", "At least five people were killed in a strike on a Kyiv shopping centre", 5),
         "bbc10": ("bbc-7dac2", "including 10 in the heart of the capital", 10),
         "bbc25": ("bbc-7dac2", "25 people were killed across Ukraine", 25),
         "hindu33": ("thehindu-0658a", "the Russian attacks have killed at least 33 civilians", 33),
         "cna21": ("cna-ef602", "one of a series that killed at least 21 people in the Ukrainian capital", 21)}

    def kyiv(name, want_list, want_label, *figs, blank_time=None, places=None):
        """Feed the desk two real figures with the scope given here; code must file and label them."""
        d = Desk(Corpus.load(ROOT / "evals" / "snapshot.json"), "Kyiv strikes")
        d.search_coverage("Kyiv strike killed")
        d.search_coverage("Kyiv shopping centre attack")
        vs = []
        for n, key in enumerate(figs):
            aid, quote, num = Q[key]
            d.found.setdefault(aid, d.corpus.articles[aid])
            d.read_article(aid)
            vs.append({"value": str(num), "article_id": aid, "quote": quote, "number": num,
                       "place": (places or ["Kyiv", "Kyiv"])[n], "period": "the day in question"})
        if blank_time:
            d.read[Q[blank_time][0]]["published"] = ""
        got = d.finish("ok", "s", [claim("People were killed.", (vs[0]["article_id"], vs[0]["quote"]))],
                       [{"issue": "people killed", "versions": vs}])
        r = d.report or {}
        found = [(k, e["label"]) for k in ("conflicts", "possible_updates", "different_measures") for e in r.get(k, [])]
        ok = bool(got.get("accepted")) and found == [(want_list, want_label)]
        results.append(ok)
        print(f"{'PASS' if ok else 'FAIL'}  {name}" + ("" if ok else f"   got: {got} {found}"))

    kyiv("Kyiv: different scope (Kyiv 8, all Ukraine 25) -> different measures",
         "different_measures", "different measures", "guardian8", "bbc25", places=["Kyiv", "all Ukraine"])
    kyiv("Kyiv: higher figure in the newer article, 3 h apart (8 then 10) -> possible update",
         "possible_updates", "possible update", "guardian8", "bbc10")
    kyiv("Kyiv: 'at least 33' an hour after a smaller 5 -> possible update (and not the 2-hour conflict)",
         "possible_updates", "possible update", "abc5", "hindu33")
    kyiv("Kyiv: an OLDER 'at least 10' against a newer 8 is not an update -> conflict (possible correction)",
         "conflicts", "conflict (possible correction)", "fox10", "guardian8")
    kyiv("Kyiv: the case from the run of 16:38, 'at least 21' then 8 within an hour -> conflict",
         "conflicts", "conflict", "cna21", "guardian8")
    kyiv("Kyiv: lower figure in the newer article, 4 h apart (5 then 4) -> conflict (possible correction)",
         "conflicts", "conflict (possible correction)", "abc5", "guardian4")
    kyiv("Kyiv: different figures published 63 minutes apart (5 and 4) -> conflict",
         "conflicts", "conflict", "abc5", "hindu4")
    kyiv("Kyiv: one publish time unknown -> conflict (time unknown)",
         "conflicts", "conflict (time unknown)", "guardian8", "bbc10", blank_time="bbc10")
    kyiv("MUTATION: the same 8 and 10 with the times left in place is a possible update, not a conflict",
         "possible_updates", "possible update", "guardian8", "bbc10")

    d = Desk(Corpus.load(ROOT / "evals" / "snapshot.json"), "Kyiv strikes")
    d.search_coverage("Kyiv strike killed")
    d.search_coverage("Kyiv shopping centre attack")
    for aid in ("bbc-7dac2", "cna-ef602"):
        d.found.setdefault(aid, d.corpus.articles[aid])
        d.read_article(aid)
    got = d.finish("ok", "s", [claim("People were killed.", ("bbc-7dac2", Q["bbc5"][1]))], [])
    r = d.report or {}
    not_read, no_cov = r.get("found_not_read", []), r.get("regions_without_coverage", [])
    ok = (bool(got.get("accepted")) and "The Guardian" in not_read and "BBC News" not in not_read
          and "Europe" not in no_cov and set(no_cov) <= {a["region"] for a in d.corpus.articles.values()})
    results.append(ok)
    print(f"{'PASS' if ok else 'FAIL'}  outlets found but never read are listed, and regions with no coverage found"
          + ("" if ok else f"   got: {got} {not_read} {no_cov}"))

    # ---- times read from a page: modified time and live-blog entries, never guessed -----------
    page = ('<html><head><meta property="article:modified_time" content="2026-12-03T13:30:00+00:00">'
            '<script type="application/ld+json">{"@type": "LiveBlogPosting", "liveBlogUpdate": ['
            '{"@type": "BlogPosting", "datePublished": "2026-12-03T09:50:00Z", "articleBody": "Four people were killed at the mall."},'
            '{"@type": "BlogPosting", "datePublished": "2026-12-03T12:10:00Z", "articleBody": "The toll at the mall has risen to five."}'
            ']}</script></head><body><p>text</p></body></html>')
    modified, entries = page_times(page)
    art = {"published": "Thu, 03 Dec 2026 08:00:00 GMT", "modified": modified, "entries": entries}
    got = [modified, len(entries), iso(figure_time(art, "risen to five")[0]), figure_time(art, "risen to five")[1],
           figure_time(art, "a sentence in no entry")[1], page_times("<html><p>no times here</p></html>")[0],
           figure_time({"published": "", "modified": "unknown", "entries": []}, "x")[1]]
    want = ["2026-12-03T13:30Z", 2, "2026-12-03T12:10Z", "live-blog entry", "page modified", "unknown", "unknown"]
    results.append(got == want)
    print(f"{'PASS' if got == want else 'FAIL'}  page times: modified time and live-blog entry time are read, "
          f"and a page that states none gives 'unknown'" + ("" if got == want else f"   got: {got}"))

    # ---- the judge's one send-back, with a stand-in judge (no model) ---------------------------
    def strict(items):      # flags every claim
        return {it["n"]: {"supported": False, "reason": "adds a detail"} for it in items}

    def broken(items):
        raise RuntimeError("judge unreachable")

    ONE = lambda a: [claim("2,000 people were evacuated.", (a, A_Q))]  # noqa: E731
    d, (a, b) = desk_for("s03_numbers_conflict", searches=2)
    d.judge = strict
    got = d.finish("ok", "s", ONE(a), [])
    ok = got.get("accepted") is False and got.get("judge") is True and not d.finished and d.rejections == 0
    again = d.finish("ok", "s", ONE(a), [])
    ok = ok and again.get("accepted") is True and d.report["judge_sent_back"] == 1
    results.append(bool(ok))
    print(f"{'PASS' if ok else 'FAIL'}  the judge sends a report back once, then the report is accepted"
          + ("" if ok else f"   got: {got} then {again}"))
    d, (a, b) = desk_for("s03_numbers_conflict", searches=2)
    check("MUTATION: with no judge attached the same report is accepted first time", d.finish("ok", "s", ONE(a), []), True)
    d, (a, b) = desk_for("s03_numbers_conflict", searches=2)
    d.judge = strict
    got = d.finish("ok", "s", [claim("The mayor resigned.", (a, "the mayor resigned on Sunday evening"))], [])
    ok = got.get("accepted") is False and not got.get("judge") and d.judge_sent_back == 0
    results.append(bool(ok))
    print(f"{'PASS' if ok else 'FAIL'}  a report that fails a code check is rejected by code, and the judge is not asked")
    d, (a, b) = desk_for("s03_numbers_conflict", searches=2)
    d.judge = broken
    got = d.finish("ok", "s", ONE(a), [])
    ok = got.get("accepted") is True and "could not be asked" in d.report["judge_note"]
    results.append(bool(ok))
    print(f"{'PASS' if ok else 'FAIL'}  a judge that cannot be reached does not hold the report up, and the report says so")
    d, (a, b) = desk_for("s03_numbers_conflict", searches=2)
    saved = [{"role": "assistant", "tool_calls": [{"id": "c1", "function": {"name": "finish", "arguments": "{}"}}]},
             {"role": "tool", "tool_call_id": "c1", "content": json.dumps({"accepted": False, "judge": True})}]
    n = graph_agent.restore(d, saved)
    ok = n == 0 and d.judge_sent_back == 1 and d.rejections == 0 and not d.finished
    results.append(bool(ok))
    print(f"{'PASS' if ok else 'FAIL'}  after a restart, a judge send-back is not replayed and is remembered as used")

    # Independence, on real saved articles. Pairs were read by hand on 2026-12-04.
    snap = Corpus.load(ROOT / "evals" / "snapshot.json").articles

    def pair(name, a, b, want_one_source):
        why = same_source(snap[a], snap[b])
        ok = bool(why) is want_one_source
        results.append(ok)
        print(f"{'PASS' if ok else 'FAIL'}  {name}" + (f"   ({why})" if why else ""))

    pair("real: NPR and The Hindu carrying the same AP report are one source", "npr-a46eb", "thehindu-c84eb", True)
    pair("real: ABC News and CNA under an identical headline are one source", "abc-440f7", "cna-8d676", True)
    pair("real: France 24 and The Hindu under the same headline are one source", "france24-7fc65", "thehindu-0658a", True)
    pair("real: BBC and Deutsche Welle writing separately are independent", "bbc-91357", "dw-9ccd2", False)
    pair("real: BBC and CNA sharing one quoted sentence stay independent", "bbc-91357", "cna-e916e", False)
    keep = desk_mod.SHARED_SENTENCES
    desk_mod.SHARED_SENTENCES = 10_000
    pair("MUTATION: without the shared-sentence rule, NPR and The Hindu count as two sources",
         "npr-a46eb", "thehindu-c84eb", False)
    desk_mod.SHARED_SENTENCES = keep

    desk_mod.VERIFY = False
    d, (a, b) = desk_for("s03_numbers_conflict")
    check("MUTATION: with the checks switched off, the made-up quote is accepted",
          d.finish("ok", "s", [claim("The mayor resigned.", (a, "the mayor resigned on Sunday evening"))], []), True)
    desk_mod.VERIFY = True

    print(f"\n{sum(results)}/{len(results)} guard checks passed")
    sys.exit(0 if all(results) else 1)


if __name__ == "__main__":
    main()
