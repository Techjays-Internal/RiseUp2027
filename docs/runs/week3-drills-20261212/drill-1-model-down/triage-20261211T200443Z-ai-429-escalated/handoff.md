# Escalation: llm-gateway-demo (dev) needs an engineer

Triage triage-20261211T200443Z · 2026-12-11T20:04:43Z · no runbook was run and nothing was changed.

**Why escalated:** the AI triage failed: AI triage: claude-code: success: You've hit your org's monthly spend limit · run /usage-credits to ask your admin for a higher limit · your 5-hour limit resets 2:40am (Asia/Calcutta): claude -p failed (exit 1): {"duration_api_ms":0,"stop_reason":"stop_sequence","session_id":"0809613e-c3fa-4f18-9a10-396f6c03c0e2","total_cost_usd":0,"usage":{"output_tokens_details":{"thinking_tokens":0},"input_tokens":0,"cache_creation_input_tokens":0,"cache_read_input_tokens":0,"output_tokens":0,"server_tool_use":{"web_search_requests":0,"web_fetch_requests":0},"service_tier":"standard","cache_creation":{"ephemeral_1h_input_tokens":0,"ephemeral_5m_input_tokens":0},"inference_geo":"","iterations":[],"speed":"standard","fallback_credit":null},"modelUsage":{},"permission_denials":[],"terminal_reason":"api_error","fast_mode_state":"off","fast_mode_disabled_reason":"sdk_opt_in_required","subagent_stats":{"spawned":0,"requested":{"background":0,"foreground":0,"unset":0},"started_in_background":0,"max_depth":0,"spawned_by_subagents":0,"completed":0,"failed":0,"killed":{"parent":0,"user":0,"system":0},"refused":{"depth_limit":0,"concurrency_limit":0,"budget":0},"by_type":{}},"safety_stops":0,"is_error":true,"num_turns":1,"subtype":"success","api_error_status":429,"api_error_type":"rate_limit_error","api_error_origin":"first_party","api_error":"usage_limit_reached","result":"You've hit your org's monthly spend limit · run /usage-credits to ask your admin for a higher limit · your 5-hour limit resets 2:40am (Asia/Calcutta)","type":"result","duration_ms":658,"uuid":"aa82ac9a-9c70-4668-a594-d821a2a4d7f5","queued_turn_count":0,"result_index":0,"credential_expires_at":"2027-01-08T17:49:41.579Z"}

## Alarm

- llm-gateway-demo-model-no-running-tasks: Maximum RunningTaskCount < 1 for 5 × 60 s, in ALARM since 2026-12-11T20:04:16Z

## Checks

3/4 healthy; failing: model

## Records

- Evidence: <repo>/.infra-pilot/runs/llm-gateway-demo/triage-20261211T200443Z/evidence.md
- Proposal: <repo>/.infra-pilot/runs/llm-gateway-demo/triage-20261211T200443Z/proposal.json
- Investigation: <repo>/.infra-pilot/runs/llm-gateway-demo/triage-20261211T200443Z/investigation.md
