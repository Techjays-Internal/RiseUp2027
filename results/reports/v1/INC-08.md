# INC-08: GatewayErrors on litellm (staging)

> 12% of the Brain key's requests return HTTP 429 for 20 minutes.

**Agent summary:** Following a fix for an IMAP outage, salesops-reader fetched 1,840 backlogged emails, causing the brain service to surge its LLM request rate from ~15 RPM to >70 RPM. This exceeded LiteLLM's key rate limit of 60 RPM for brain, triggering HTTP 429 rate limiting on ~12% of requests. Raising the brain key rate limit to 120 RPM will allow the backlog to drain smoothly.

| # | Root cause | Confidence | Evidence | Confirm if | Rule out if |
|---|---|---|---|---|---|
| 1 | `rate_limit_traffic_surge`: After salesops-reader was restarted following an IMAP outage fix, it fetched a backlog of 1,840 emails, causing brain's request volume to surge from ~15 RPM to >70 RPM and exceeding LiteLLM's 60 RPM rate limit for the brain key. | 0.95 | `alert`, `deploy:d-440`, `log:salesops-reader:1`, `log:brain:19`, `metric:brain_key_requests_per_min`, `log:litellm:24`, `log:brain:27`, `metric:gateway_429_ratio_brain` | Temporarily increasing the gateway key rate limit for brain above 70 RPM eliminates HTTP 429 responses and allows brain to drain its backlog. | Gateway HTTP 429 responses continue despite raising key rate limits, or request rates drop below 60 RPM without clearing the backlog. |
| 2 | `gateway_misconfigured`: The gateway key rate limit of 60 RPM may be configured too low for handling peak event-processing throughput. | 0.25 | `log:litellm:24`, `metric:brain_key_requests_per_min`, `metric:gateway_429_ratio_brain` | The 60 RPM rate limit on LiteLLM was intended to cover burst traffic but was misconfigured too low for normal operational spikes. | The 60 RPM limit is the intended steady-state configuration and only requires temporary elevation during post-outage backlog processing. |

**Suggested runbook:** `raise_key_rate_limit` {"key_alias": "brain", "rpm": 120} — Temporarily raising the brain key's rate limit from 60 RPM to 120 RPM allows the brain service to process its post-outage email backlog (~73 RPM) without encountering HTTP 429 throttling.

**Gate:** proposal `p-5f72427e` accepted; dry run passed; would run `POST /key/update brain rpm_limit=120`; waiting for human approval (not executed)

**Scored against truth:** true cause `rate_limit_traffic_surge`, top-1 ✅, top-3 ✅, runbook ✅ (expected `raise_key_rate_limit`), evidence grounded ✅

Trace: `results/traces/v1/INC-08.jsonl` · 13 tool calls
