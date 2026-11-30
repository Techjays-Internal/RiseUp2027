"""Command-line entry point: the headless way to run the agent.

    python -m medbuddy.cli "Dad takes Telma 40 and Glycomet 500 twice a day"
    python -m medbuddy.cli --trace "..."      # also print every step
    python -m medbuddy.cli --json "..."       # machine-readable output
"""
import argparse
import json

from .graph import run_agent


def money(value):
    return "-" if value is None else f"₹{value:,.0f}"


def print_answer(result):
    answer = result["answer"]
    meds = answer.get("medicines", [])
    if meds:
        print(f"\n{'Medicine':<22}{'Salt':<38}{'Brand/mo':>10}{'Generic/mo':>12}")
        for m in meds:
            name = m["input_name"] if m["identified"] else f"{m['input_name']} (unknown)"
            salt = f"{m.get('salt') or '-'} {m.get('strength') or ''}".strip()
            generic = money(m.get("generic_monthly_inr")) if m.get("generic_available") else "no generic"
            print(f"{name[:21]:<22}{salt[:37]:<38}{money(m.get('brand_monthly_inr')):>10}{generic:>12}")
        # Only medicines with both prices can show a saving.
        both = [m for m in meds if m.get("generic_available")
                and m.get("brand_monthly_inr") is not None and m.get("generic_monthly_inr") is not None]
        brand = sum(m["brand_monthly_inr"] for m in both)
        generic = sum(m["generic_monthly_inr"] for m in both)
        if brand:
            print(f"{'Switchable total':<60}{money(brand):>10}{money(generic):>12}")
    for flag in answer.get("interactions", []):
        print(f"\n[{flag['severity'].upper()}] {' + '.join(flag['salts'])}: {flag['explanation']}")
    print(f"\nVerdict: {answer['verdict']}\n\n{answer['message']}")
    u = result["usage"]
    print(f"\n{u['model_calls']} model calls, {u['tool_calls']} tool calls, "
          f"{u['input_tokens']}+{u['output_tokens']} tokens, {u['latency_ms']} ms")
    print(f"Trace: {result['trace_path']}")


def print_trace(records):
    print("\nTrace")
    for r in records:
        if r["kind"] == "model_call":
            calls = ", ".join(c["name"] for c in r["tool_calls"]) or "text"
            print(f"  [{r['step']:>2}] model  -> {calls}  ({r['input_tokens']}+{r['output_tokens']} tok, "
                  f"{r['latency_ms']} ms)")
        elif r["kind"] == "tool_call":
            print(f"  [{r['step']:>2}] tool   {r['tool']}({json.dumps(r['args'])[:80]})  "
                  f"({r['latency_ms']} ms)")
        else:
            print(f"  [{r['step']:>2}] {r['kind']}")


def main():
    parser = argparse.ArgumentParser(description="Medicine Buddy")
    parser.add_argument("message", nargs="+", help="what the family member types")
    parser.add_argument("--thread", help="continue an earlier conversation")
    parser.add_argument("--trace", action="store_true", help="print every step")
    parser.add_argument("--json", action="store_true", help="print the raw result as JSON")
    args = parser.parse_args()

    result = run_agent(" ".join(args.message), thread_id=args.thread)
    if args.json:
        print(json.dumps({k: v for k, v in result.items() if k != "trace"}, indent=2, ensure_ascii=False))
        return
    if args.trace:
        print_trace(result["trace"])
    print_answer(result)


if __name__ == "__main__":
    main()
