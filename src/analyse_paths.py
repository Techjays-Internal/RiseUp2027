"""How often does the agent actually choose a different path?

A loop that always takes the same route through its tools is a pipeline with
extra steps. This reads every saved trace and reports the distinct tool-call
sequences per scenario, so the question is answered with counts rather than
intuition.

    python src/analyse_paths.py
    python src/analyse_paths.py --dir traces

No model calls. Reads traces/ by default and falls back to the committed
examples, so it still says something on a fresh clone.
"""
import argparse, collections, glob, json, os


def load(path):
    try:
        lines = [json.loads(l) for l in open(path, encoding="utf-8") if l.strip()]
    except (json.JSONDecodeError, OSError):
        return None
    if not lines:
        return None
    header, events = lines[0], lines[1:]
    seq = []
    for e in events:
        if e.get("kind") == "model_call":
            seq.extend(e.get("tool_calls") or ["<final>"])
    return header, tuple(seq)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default="traces")
    a = ap.parse_args()

    files = sorted(glob.glob(os.path.join(a.dir, "*.jsonl")))
    if not files:
        files = sorted(glob.glob(os.path.join("evals", "example-traces", "*.jsonl")))
        print(f"(no traces in {a.dir}/ - using the committed examples)\n")
    if not files:
        print("No traces found. Run src/agent.py once first.")
        return

    runs = collections.defaultdict(list)
    for f in files:
        got = load(f)
        if not got:
            continue
        h, seq = got
        tok = h["totals"]["prompt_tokens"] + h["totals"]["completion_tokens"]
        cost = h["totals"].get("cost_usd")  # absent in traces predating pricing
        runs[h["scenario"]].append((seq, tok, cost))

    total = sum(len(v) for v in runs.values())
    on_main = 0
    print(f"{total} runs across {len(runs)} scenarios\n")
    for sid in sorted(runs):
        seqs = collections.Counter(s for s, _, _ in runs[sid])
        toks = [t for _, t, _ in runs[sid]]
        costs = [c for _, _, c in runs[sid] if c is not None]
        main_seq, main_n = seqs.most_common(1)[0]
        on_main += main_n
        money = (f"  cost ${min(costs):.4f}-${max(costs):.4f}" if costs else "")
        print(f"{sid}  runs={len(runs[sid])}  distinct paths={len(seqs)}  "
              f"tokens {min(toks):,}-{max(toks):,}{money}")
        for seq, n in seqs.most_common():
            mark = " " if seq == main_seq else "*"
            print(f"   {mark}x{n}  {' -> '.join(seq)}")
        print()

    print("-" * 70)
    pct = 100 * on_main / total if total else 0
    print(f"{on_main}/{total} runs ({pct:.0f}%) took their scenario's most common path.")
    print("Branching is driven by one boolean: whether validate_constraints")
    print("returned feasible. Lines marked * are the deviations - inspect them,")
    print("they are where both the retries and the silent_relaxation bug live.")


if __name__ == "__main__":
    main()
