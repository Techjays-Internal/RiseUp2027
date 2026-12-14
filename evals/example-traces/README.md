# Example traces

Full traces are gitignored - they accumulate fast. These three are kept because
each shows something worth reading.

| file | what it shows |
|---|---|
| `feasible-raw-loop-S001.jsonl` | the happy path: extract, validate, solve, summarise in four model calls |
| `infeasible-raw-loop-S003.jsonl` | the conflict path: the solver reports infeasibility, the agent names the rule and refuses to allocate |
| `silent-relaxation-pydantic-S003.jsonl` | the failure that matters: validate says infeasible, the agent re-validates with the occupancy floor removed, gets `feasible: true`, and solves anyway |

Format: one JSON object per line. The first line is the run header; after that,
`kind: "model_call"` lines carry tokens and latency, `kind: "tool_call"` lines
carry the tool name, arguments and a preview of the result.
