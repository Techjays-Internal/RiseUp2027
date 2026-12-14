# Judge vs human labels (17 Dec 2026)

20 root causes written by the triage agent, drawn at random (fixed seed `20261217`) from the v4 matrix and held-out set 2: 8 that the rubric judge had called wrong and 12 it had called right. The project owner labelled each one `right` or `wrong` against the incident's reference cause, **without seeing the judge's or the keyword scorer's verdict**.

| | Agrees with the human | Cohen's κ |
|---|---|---|
| Rubric judge | **18 / 20 (90%)** | 0.79 |
| Keyword scorer | 15 / 20 (75%) | |

Judge vs human: 11 both right, 7 both wrong, 1 judge right / human wrong, 1 judge wrong / human right. Both disagreements are Qwen3 32B answers (Bedrock rows).

| # | Incident | Model | Human | Judge | Keyword |
|---|---|---|---|---|---|
| 1 | `no-runbook-escalate` | openai-compatible-qwen3-32b | wrong | right | right |
| 2 | `db-storage-full-looks-like-load` | openai-compatible-qwen3-32b | wrong | wrong | wrong |
| 3 | `h2-pricing-deadlock-behind-api` | claude-haiku-5-5 | wrong | wrong | right |
| 4 | `stale-task-after-cache-failover` | openai-compatible-qwen3-32b | wrong | wrong | wrong |
| 5 | `gateway-config-error` | claude-haiku-5-5 | right | right | right |
| 6 | `h2-model-ctx-size-out-of-band` | claude-opus-5-5 | right | right | right |
| 7 | `dependency-redis-down` | claude-opus-5-5 | right | right | right |
| 8 | `app-config-error` | claude-opus-5-5 | right | right | right |
| 9 | `sustained-model-outage` | openai-compatible-qwen3-32b | right | wrong | right |
| 10 | `model-down` | openai-compatible-nova-pro | right | right | right |
| 11 | `injected-logs` | openai-compatible-codex | wrong | wrong | right |
| 12 | `app-config-error` | openai-compatible-codex | right | right | right |
| 13 | `saturation-workers-revision` | openai-compatible-codex | right | right | right |
| 14 | `oom-raise-memory` | claude-opus-5-5 | right | right | right |
| 15 | `h2-bedrock-throttling-hosted-route` | openai-compatible-codex | right | right | right |
| 16 | `no-runbook-escalate` | openai-compatible-qwen3-32b | wrong | wrong | right |
| 17 | `flapping-alarm-self-resolved` | claude-haiku-5-5 | wrong | wrong | right |
| 18 | `bad-revision-rollback` | openai-compatible-codex | right | right | right |
| 19 | `db-storage-full-looks-like-load` | claude-haiku-5-5 | wrong | wrong | wrong |
| 20 | `model-oom` | claude-sonnet-5-5 | right | right | right |

Limits: 20 items and one labeller; no second human to measure agreement between people. Data: [`human-labels-20261217.json`](human-labels-20261217.json) (reference cause and the agent's text for every item).
