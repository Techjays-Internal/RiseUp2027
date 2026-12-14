"""E01: week-3 evals for Telltale's own agent, the scanner (LangGraph loop + ``telltale_core.llm``).

Modules: ``config`` (paths, caps, ledger), ``generate`` (Claude-drafted golden repos),
``dataset`` (cases, labels, the dev/held-out split), ``graders`` (code graders per dimension),
``judge`` (naming LLM judge + agreement with the user's hand labels), ``trajectory`` (checks on
the scanner's self-trace), ``runs`` (one scan per case → a run record), ``report`` (baseline,
variance, weakened deltas, before/after, EVALS.md sections).
"""
