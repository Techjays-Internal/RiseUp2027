# Live-model traces

One JSONL line per event (model call and tool call: arguments, result size, tokens, cost, latency) from real runs of
`anthropic/claude-haiku-5-5` on the Pydantic AI engine, one per kind of case. They show the model picking different
tools for different inputs: it asks for `log_stats` and `match_signatures` together in its first step, then drills into
the suspicious IPs with `query_logs` (in the benign case, to check the hits in context), and only then writes the report.

| File | Case | What the run shows |
|---|---|---|
| `03_sqli_single_a.jsonl` | one SQL-injection campaign | signature sweep finds the lead, drill-down confirms it |
| `08_two_campaigns.jsonl` | two campaigns from different IPs | both found and kept separate |
| `09_low_and_slow.jsonl` | 10 attack requests hidden in 2,000 | the whole-window sweep finds them |
| `11_benign_but_scary.jsonl` | harmless "union select" blog searches | hits are checked in context and not reported as an attack |

Regenerate your own with `python -m evals.run_evals --cases 03,08` (traces are written to `traces/`, which is gitignored).
