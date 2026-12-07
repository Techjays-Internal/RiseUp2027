# Prompt v1 vs v2 (15 cases, LangGraph engine)

| Prompt / model | Pass | Scams labelled with a pattern | Scams naming the impersonated brand | Reasons citing a tool result | Avg tokens | Avg latency |
|---|---|---|---|---|---|---|
| v1-haiku | 15/15 | 0/7 | 1/7 | 1/15 | 4,316 | 8.0 s |
| v2-haiku | 15/15 | 7/7 | 6/7 | 15/15 | 8,440 | 8.8 s |
| v1-sonnet | 15/15 | 0/7 | 1/7 | 0/15 | 4,127 | 10.4 s |
| v2-sonnet | 15/15 | 7/7 | 7/7 | 15/15 | 8,109 | 8.7 s |
