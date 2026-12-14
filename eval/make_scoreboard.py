"""Turn eval/results/scores.json into eval/scoreboard.md.

    python -m eval.make_scoreboard [scores.json] [scoreboard.md]
"""
import json
import sys
from pathlib import Path

ORDER = ["Status correct", "Required roles found, in the right phases", "Hidden specialists found",
         "Decoys not staffed", "Scorecards test the SOW's stack", "Numbers add up",
         "Effort within 15% of SOW estimate", "Open questions cover the undecided items",
         "No invented technology", "Interview anchors are calibrated"]
SHORT = {"Status correct": "Status", "Required roles found, in the right phases": "Roles",
         "Hidden specialists found": "Hidden specialists", "Decoys not staffed": "Decoys avoided",
         "Scorecards test the SOW's stack": "Stack tested", "Numbers add up": "Numbers add up",
         "Effort within 15% of SOW estimate": "Effort ±15%", "Open questions cover the undecided items": "Questions asked",
         "No invented technology": "No invented tech", "Interview anchors are calibrated": "Anchors (judge)"}


def _safe_console():
    for st in (sys.stdout, sys.stderr):
        try:
            st.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


def main():
    _safe_console()
    src = Path(sys.argv[1] if len(sys.argv) > 1 else "eval/results/scores.json")
    dst = Path(sys.argv[2] if len(sys.argv) > 2 else "eval/scoreboard.md")
    rows = json.loads(src.read_text(encoding="utf-8"))
    L = ["# Scoreboard", "", f"Source: `{src}`. 1.0 = full marks; ✗ = below the metric's pass threshold; · = not applicable to this SOW.", "",
         "**Read \"Effort ±15%\" with care.** It is the distance from the client's own estimate, not correctness. The baseline passes it "
         "because it sizes to the estimate it is given: with the estimate deleted from the SOW it sized 12% to 20% above it "
         "(experiment E1, `eval/experiments/README.md`). The kit sizes from the work and flags the gap instead.", ""]
    for sow in dict.fromkeys(r["sow"] for r in rows):
        L += [f"## {sow}", "", "| Run | " + " | ".join(SHORT[m] for m in ORDER) + " | Check rounds (extract/write) | Time | Cost |",
              "|---|" + "---|" * (len(ORDER) + 3)]
        for r in (x for x in rows if x["sow"] == sow):
            cells = []
            for m in ORDER:
                v = r["metrics"].get(m)
                cells.append("·" if v is None else ("err" if v["score"] is None else f"{v['score']:g}{'' if v['pass'] else ' ✗'}"))
            cr = r.get("check_rounds")
            cr = f"{cr['extract']}/{cr['write']}" if cr else "none (no checker)"
            t = f"{r['seconds']:.0f}s" if r.get("seconds") else ""
            c = f"${r['cost_usd']:.2f}" if r.get("cost_usd") else ""
            L.append(f"| {r['run']} | " + " | ".join(cells) + f" | {cr} | {t} | {c} |")
        L.append("")
        L.append("Reasons for every score below 1:")
        L.append("")
        for r in (x for x in rows if x["sow"] == sow):
            for m in ORDER:
                v = r["metrics"].get(m)
                if v and v["score"] is not None and v["score"] < 1 and m != "Interview anchors are calibrated":
                    L.append(f"- {r['run']} · {SHORT[m]}: {v['reason']}")
        L.append("")
    dst.write_text("\n".join(L), encoding="utf-8")
    print(f"written {dst}")


if __name__ == "__main__":
    main()
