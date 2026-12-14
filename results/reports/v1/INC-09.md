# INC-09: GatewayErrors on litellm (staging)

> 100% of requests to gateway model 'gemini' fail for 30 minutes; base and ft are fine.

**Agent summary:** All requests to gateway model alias 'gemini' are failing with HTTP 404 NOT_FOUND because upstream model 'gemini-2.5-flash' has been retired by the provider. Local models ('ft' and 'base') continue to function normally. Recommend running switch_gateway_model to point alias 'gemini' to 'gemini-3.5-flash'.

| # | Root cause | Confidence | Evidence | Confirm if | Rule out if |
|---|---|---|---|---|---|
| 1 | `upstream_model_retired`: The upstream provider retired or deprecated model 'gemini-2.5-flash', causing 100% of requests routed to the 'gemini' alias in LiteLLM to fail with HTTP 404 NOT_FOUND. | 0.95 | `alert`, `metric:gateway_error_ratio_gemini`, `log:litellm:23`, `log:litellm:26` | Switching the 'gemini' gateway alias to 'gemini-3.5-flash' restores successful completion requests and brings gateway_error_ratio_gemini back to 0. | Google Gemini API confirms gemini-2.5-flash is active and accepting generateContent requests. |
| 2 | `gateway_misconfigured`: The gateway alias 'gemini' is mapped to an invalid model endpoint in the LiteLLM routing configuration. | 0.35 | `deploy:d-436`, `log:litellm:23` | LiteLLM config maps the 'gemini' alias to an incorrectly formatted or non-existent model string. | The gateway configuration was unchanged when requests began failing at 2026-12-16T03:00:00Z. |

**Suggested runbook:** `switch_gateway_model` {"alias": "gemini", "target": "gemini-3.5-flash"} — Switching the 'gemini' gateway alias to 'gemini-3.5-flash' will point LiteLLM requests at a supported active upstream model and clear the 100% error rate.

**Gate:** proposal `p-d53c7226` accepted; dry run passed; would run `litellm config: gemini -> gemini/gemini-3.5-flash; restart litellm`; waiting for human approval (not executed)

**Scored against truth:** true cause `upstream_model_retired`, top-1 ✅, top-3 ✅, runbook ✅ (expected `switch_gateway_model`), evidence grounded ✅

Trace: `results/traces/v1/INC-09.jsonl` · 9 tool calls
