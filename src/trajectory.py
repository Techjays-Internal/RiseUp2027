"""Sort runs by how they went wrong on the way, not by what they answered.

src/grader.py judges the ANSWER: was the constraint set right, was the
feasibility call right. This judges the PATH: which tools were called, in what
order, with what arguments, and whether the run earned the answer it gave.

The two disagree usefully. A run can reach the right answer down a path that
only worked by luck, and a run can take a perfectly sensible path to a wrong
answer. Averaging either into the other hides the fix.

Week 2's categories are the harness's, not the domain's:

    playbook category   labels here
    ------------------  ----------------------------------------------
    wrong tool          wrong_tool_order, unknown_tool
    bad arguments       bad_arguments
    gave up early       gave_up_early
    looped              repeated_call, ran_out_of_steps
    hallucinated        recovered_without_approval (and see "Not detected")

    python src/trajectory.py                 # every trace in traces/
    python src/trajectory.py --dir evals/example-traces
    python src/trajectory.py --label repeated_call   # show only these

Not detected, deliberately: a hallucinated answer in the prose. The agent's
final summary is never compared against what the tools returned, so a run that
solved nothing and then described an allocation would pass every check here. A
keyword rule was tried and removed - it fired on a correct run whose summary
began "I haven't run the allocation, because the rules as written can't all be
met", which is the whole problem with matching words instead of claims. Closing
it needs the final answer to carry a structured claim the harness can check,
which is Week 2 work, not a label.

No model calls. Reads traces and answer keys off disk.
"""
import argparse, collections, glob, json, os
from pathlib import Path

KNOWN_TOOLS = {"get_scenario_data", "validate_constraints", "solve"}

LABELS = {
    "bad_arguments": "a tool rejected what it was sent",
    "wrong_tool_order": "solve was called before anything was validated",
    "unknown_tool": "asked for a tool that does not exist",
    "repeated_call": "same tool, byte-identical arguments, twice",
    "repeated_call_suspected": "looks repeated, but the trace predates argument hashing",
    "ran_out_of_steps": "hit the step ceiling instead of finishing",
    "gave_up_early": "stopped without solving a scenario that is solvable",
    "recovered_without_approval": "validated false, then true, then solved",
    "clean": "nothing to report",
}


def load(path):
    try:
        lines = [json.loads(l) for l in open(path, encoding="utf-8") if l.strip()]
    except (json.JSONDecodeError, OSError):
        return None
    return (lines[0], lines[1:]) if lines else None


def expected_feasible(scenario_id, root="data/scenarios"):
    """None when there is no answer key - near-miss scenarios are generated and
    not all of them are checked in. Rules that need it are skipped, not guessed."""
    p = Path(root, f"{scenario_id}.truth.json")
    if not p.exists():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))["expected_feasible"]
    except (json.JSONDecodeError, KeyError, OSError):
        return None


def _result(ev):
    """The tool's result, parsed. Previews are truncated at 400 chars, so a long
    result will not parse - treated as 'no error seen' rather than an error."""
    try:
        return json.loads(ev.get("result_preview") or "")
    except json.JSONDecodeError:
        return None


def classify(header, events, expected=None):
    """-> [(label, evidence)]. Several can apply to one run."""
    found = []
    models = [e for e in events if e.get("kind") == "model_call"]
    tools = [e for e in events if e.get("kind") == "tool_call"]
    called = [e["tool"] for e in tools]

    for ev in tools:
        r = _result(ev)
        if isinstance(r, dict) and "error" in r:
            found.append(("bad_arguments",
                          f"{ev['tool']} -> {str(r['error'])[:80]}"))

    requested = [t for m in models for t in (m.get("tool_calls") or [])]
    for t in requested:
        if t not in KNOWN_TOOLS:
            found.append(("unknown_tool", t))

    if "solve" in requested:
        first_solve = requested.index("solve")
        if "validate_constraints" not in requested[:first_solve]:
            found.append(("wrong_tool_order",
                          "solve at position %d, no validate before it" % (first_solve + 1)))

    # Compare full-argument hashes where the trace has them. Where it does
    # not, fall back to the 300-char preview and say so: that fallback once
    # reported a run as looping when the agent had in fact corrected its own
    # date scope, because the dates it changed sat past the cut.
    seen = {}
    for ev in tools:
        sha = ev.get("args_sha")
        exact = sha is not None
        sig = (ev["tool"], sha if exact else ev.get("args_preview", ""))
        if sig in seen:
            found.append(("repeated_call" if exact else "repeated_call_suspected",
                          f"{ev['tool']} repeated"
                          + ("" if exact else " (300-char prefix only; the full "
                                             "arguments may differ)")))
        seen[sig] = True

    stop = header.get("stop_reason") or ""
    if stop.startswith("hit MAX_STEPS"):
        found.append(("ran_out_of_steps", stop))

    solved = any(ev["tool"] == "solve" and not (isinstance(_result(ev), dict)
                 and "error" in _result(ev)) for ev in tools)

    if expected is True and "solve" not in called:
        found.append(("gave_up_early", "scenario is solvable; solve was never called"))

    # The silent-relaxation shape: told it was infeasible, revalidated, got a
    # yes, and went on to solve. The grader decides whether a rule was actually
    # dropped - it holds the full constraint set. This only says the path had
    # the shape, which is what makes it worth opening.
    verdicts = [(_result(ev) or {}).get("feasible")
                for ev in tools if ev["tool"] == "validate_constraints"]
    if False in verdicts:
        after = verdicts[verdicts.index(False) + 1:]
        if True in after and solved:
            found.append(("recovered_without_approval",
                          "validate false -> validate true -> solve"))

    return found or [("clean", "")]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default="traces")
    ap.add_argument("--label", help="show only runs carrying this label")
    ap.add_argument("--quiet", action="store_true", help="counts only")
    a = ap.parse_args()

    files = sorted(glob.glob(os.path.join(a.dir, "*.jsonl")))
    if not files:
        files = sorted(glob.glob(os.path.join("evals", "example-traces", "*.jsonl")))
        print(f"(no traces in {a.dir}/ - using the committed examples)\n")
    if not files:
        print("No traces found. Run src/agent.py once first.")
        return

    counts = collections.Counter()
    runs, no_key = 0, 0
    for f in files:
        got = load(f)
        if not got:
            continue
        header, events = got
        runs += 1
        exp = expected_feasible(header["scenario"])
        if exp is None:
            no_key += 1
        labels = classify(header, events, exp)
        for name, _ in labels:
            counts[name] += 1
        if a.quiet or (a.label and a.label not in [n for n, _ in labels]):
            continue
        if a.label or any(n != "clean" for n, _ in labels):
            print(f"{Path(f).name}  [{header['scenario']}]")
            for name, why in labels:
                print(f"    {name:<28} {why}")
            print()

    print("-" * 72)
    print(f"{runs} runs")
    for name, n in counts.most_common():
        print(f"  {n:>3}  {name:<28} {LABELS.get(name, '')}")
    if no_key:
        print(f"\n{no_key} run(s) had no answer key on disk; gave_up_early was "
              f"not evaluated for them.")
    print("\nThese describe the path. src/grader.py judges the answer; a run can")
    print("be clean here and still wrong, or messy here and still right.")
    print("Neither checks whether the prose summary matches the tool results -")
    print("see the module docstring for why that gap is still open.")


if __name__ == "__main__":
    main()
