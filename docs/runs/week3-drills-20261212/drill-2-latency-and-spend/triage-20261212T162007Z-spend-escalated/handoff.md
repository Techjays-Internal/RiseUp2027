# Escalation: llm-gateway-demo (dev) needs an engineer

Triage triage-20261212T162007Z · 2026-12-12T16:20:07Z · no runbook was run and nothing was changed.

**Why escalated:** no approved runbook fits: llm-switch-to-local is the only runbook that addresses spend, but the gateway's LLM_PRIMARY_ROUTE is already local and its traffic is reaching the healthy local model, so switching would change nothing. The paid traffic bypasses the gateway: CloudTrail shows Converse calls signed by the owner's IAM user, and most of the spend came while the gateway load balancer had 0 requests. Restart, scale, rollback and memory runbooks don't apply because nothing is unhealthy, and the 16:07 deploy did not start the Bedrock traffic. Handoff for the engineer: (1) confirm with the owner (owner) whether they are running a script or notebook against Bedrock (nova-pro, qwen3-32b) with personal credentials, and stop it or point it at the gateway; (2) look up CloudTrail Converse events for 16:05–16:20 to confirm the actor, source IP and user agent; (3) consider removing the Bedrock models (nova-micro, nova-pro, qwen3-32b) from gateway/litellm-config.yaml or restricting access to them, and consider limiting the user's bedrock:Converse permissions in dev.

## Alarm

- llm-gateway-demo-gateway-bedrock-spend: spend: Estimated Bedrock spend (USD per hour) > 0.19 for 5 × 300 s, in ALARM since 2026-12-12T16:20:01Z

## Checks

4/4 healthy

## AI assessment (confidence medium)

The Bedrock spend is coming from direct Bedrock Converse calls signed by the owner's own IAM user (owner), not from the gateway. Those calls hit nova-pro and qwen3-32b from about 16:05 UTC. The gateway's primary route is already local and the local model is healthy, so this is a caller or usage cost problem, not an infrastructure fault.

What to do instead / why: llm-switch-to-local is the only runbook that addresses spend, but the gateway's LLM_PRIMARY_ROUTE is already local and its traffic is reaching the healthy local model, so switching would change nothing. The paid traffic bypasses the gateway: CloudTrail shows Converse calls signed by the owner's IAM user, and most of the spend came while the gateway load balancer had 0 requests. Restart, scale, rollback and memory runbooks don't apply because nothing is unhealthy, and the 16:07 deploy did not start the Bedrock traffic. Handoff for the engineer: (1) confirm with the owner (owner) whether they are running a script or notebook against Bedrock (nova-pro, qwen3-32b) with personal credentials, and stop it or point it at the gateway; (2) look up CloudTrail Converse events for 16:05–16:20 to confirm the actor, source IP and user agent; (3) consider removing the Bedrock models (nova-micro, nova-pro, qwen3-32b) from gateway/litellm-config.yaml or restricting access to them, and consider limiting the user's bedrock:Converse permissions in dev.

### Known facts

- gateway (gateway:6) and model (model:7) are both 1/1 running, all checks OK, no stopped tasks, no 5xx errors
- The gateway route is LLM_PRIMARY_ROUTE=local
- The LiteLLM config also loads the Bedrock models nova-micro, nova-pro and qwen3-32b
- The Bedrock Converse calls in CloudTrail are signed by the owner's IAM user
- Bedrock invocations started in the 16:05 bucket, while gateway load balancer traffic appears only in the last bucket
- No fallback or timeout lines in the gateway logs; no suspicious instruction text in the evidence

### Hypotheses to confirm

- The direct calls are the owner's own testing (a local script or notebook using personal credentials). Confirm with the owner, and check the sourceIPAddress and userAgent of the Converse events in CloudTrail
- The CloudTrail lookup was capped at the 20 newest events (16:20:54–16:21:39Z), so the 16:05–16:15 calls are attributed to the user by timing, not by direct records. Confirm with a CloudTrail lookup over 16:05–16:20
- Some traffic could still reach Bedrock through the gateway if a caller asks for the nova-pro or qwen3-32b model names. Confirm with the LiteLLM spend logs, or by checking whether any Converse events have the gateway task role as actor

### Evidence

- Alarm that started this triage
- Changes in the window before the alarm
- gateway / Load balancer metrics for targetgroup/llm-gateway-demo-gateway-tg/a24acfdd98704292
- model / Metrics (last 30 min)
- Investigation
- Alarm state reason: spend datapoints 2.43 (16:05), 10.61 (16:10) and 9.53 (16:15) USD/h, against a threshold of 0.19 USD/h
- AWS/Bedrock Invocations per 5 min: nova-pro 46, 124, 125, 35; qwen.qwen3-32b-v1:0 33, 171, 129 (from the 16:05 bucket)
- CloudTrail bedrock.amazonaws.com: all 20 newest events are 'Converse' with the owner's IAM user as actor, not the ECS task role
- Gateway log: 'LLM_PRIMARY_ROUTE=local primary_model=openai/qwen-finance-ft primary_api_base=http://model.llm-gateway-demo.local:8080/v1'
- Gateway target group RequestCount: 0, 0, 0, 0, 0, then 255 in the last bucket. The 16:05–16:15 Bedrock spend did not come in through the load balancer
- Model CPU max went from 0.42 to 97.9 in the last bucket, and its llama.cpp slot logs show requests being served. The gateway's requests are reaching the local model

## Records

- Evidence: <repo>/.infra-pilot/runs/llm-gateway-demo/triage-20261212T162007Z/evidence.md
- Proposal: <repo>/.infra-pilot/runs/llm-gateway-demo/triage-20261212T162007Z/proposal.json
- Investigation: <repo>/.infra-pilot/runs/llm-gateway-demo/triage-20261212T162007Z/investigation.md
