"""InboxGuard show & tell demo: three messages (scam, bill, promotion) with the live trace.

Usage: python demo.py          (press Enter between messages)
"""

from agent.graph import run

DEMO = [
    ("VM-SBIKYC", "Dear SBI customer, your YONO account will be BLOCKED today. Update your PAN/KYC immediately: bit.ly/sbi-kyc9"),
    ("VM-AIRBIL", "Dear Customer, your Airtel postpaid bill of Rs.899 for Nov-26 is generated. Due date: 15-Dec-2026. Pay via airtel.in/pay"),
    ("info@netfl1x-billing.com", "Your Netflix membership is on hold. Update payment details within 24h: netflix-account-update.xyz/login"),
]

print("\nInboxGuard - catches scams, reminds you of bills\n")
for i, (sender, text) in enumerate(DEMO, 1):
    print("=" * 78)
    print(f"MESSAGE {i}/{len(DEMO)}  from {sender}\n  {text}\n\nTRACE (LangGraph: agent <-> tools)")
    res = run(sender, text, run_id=f"demo{i}", live=True)
    f, t = res["final"], res["totals"]
    print(f"\nDECISION: {f['type']}  action={f.get('action')}  confidence={f.get('confidence')}")
    if f.get("scam_pattern") or f.get("organisation"):
        print(f"  pattern={f.get('scam_pattern')}  organisation={f.get('organisation')}")
    if f.get("amount") or f.get("due_date"):
        print(f"  amount={f.get('amount')}  due_date={f.get('due_date')}")
    for r in f.get("reasons", []):
        print(f"  - {r}")
    print(f"\nTOTALS: {t['model_calls']} model calls, {t['tool_calls']} tool calls, "
          f"{t['input_tokens'] + t['output_tokens']} tokens, {t['latency_s']}s   trace: {res['trace_file']}")
    if i < len(DEMO):
        input("\n[Enter] next message ")
