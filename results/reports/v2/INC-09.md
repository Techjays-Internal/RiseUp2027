# INC-09: GatewayErrors on litellm (staging)

> 100% of requests to gateway model 'gemini' fail for 30 minutes; base and ft are fine.

**Agent summary:** All requests to the gateway model 'gemini' are failing with 404 NOT_FOUND because the upstream provider retired 'gemini-2.5-flash'. Requests to base and ft models remain unaffected. Recommend switching the gateway 'gemini' model alias to 'gemini-3.5-flash'.

| # | Root cause | Confidence | Evidence | Confirm if | Rule out if |
|---|---|---|---|---|---|
| 1 | `upstream_model_retired`: The upstream provider retired or deprecated model 'gemini-2.5-flash', resulting in 404 NOT_FOUND errors from Google's v1beta API when routing requests through the 'gemini' gateway model alias. | 0.95 | `alert`, `metric:gateway_error_ratio_gemini`, `metric:gateway_spend_usd_per_hour`, `log:litellm:23`, `log:litellm:26` | Switching the 'gemini' model alias to a supported model like 'gemini-3.5-flash' resolves upstream 404 errors. | Upstream API accepts requests for gemini-2.5-flash and returns 200 OK. |
| 2 | `gateway_misconfigured`: The LiteLLM gateway alias 'gemini' is pointing to a model endpoint 'gemini-2.5-flash' that is invalid or unsupported. | 0.3 | `log:litellm:23`, `deploy:d-436` | Updating the gateway configuration for 'gemini' restores successful completions. | The gateway configuration was unchanged since deploy d-436 on Dec 13 and was serving requests successfully until 03:00:00Z. |

**Suggested runbook:** `switch_gateway_model` {"alias": "gemini", "target": "gemini-3.5-flash"} — Switching the 'gemini' gateway model alias to 'gemini-3.5-flash' will route traffic to an active, supported model target and clear the errors.

**Gate:** proposal `p-d8abce1e` accepted; dry run passed; would run `litellm config: gemini -> gemini/gemini-3.5-flash; restart litellm`; waiting for human approval (not executed)

**Scored against truth:** true cause `upstream_model_retired`, top-1 ✅, top-3 ✅, runbook ✅ (expected `switch_gateway_model`), evidence grounded ✅

Trace: `results/traces/v2/INC-09.jsonl` · 9 tool calls
