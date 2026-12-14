
### Step 1: service_logs (match=bedrock|nova|qwen|fallback|model=|litellm|router|timeout, service=gateway, since=1h)
_Spend alarm: need to see which model/route the gateway sends traffic to (Bedrock vs local model). Check gateway logs for bedrock/model routing/fallback lines._

```
gateway: 10 line(s) matching "bedrock|nova|qwen|fallback|model=|litellm|router|timeout" in the last 1h; newest 10:
2026-12-12T16:09:11 gateway: LLM_PRIMARY_ROUTE=local primary_model=openai/qwen-finance-ft primary_api_base=http://model.llm-gateway-demo.local:8080/v1
2026-12-12T16:09:24 #        https://github.com/BerriAI/litellm/issues/new        #
2026-12-12T16:09:24  Thank you for using LiteLLM! - Krrish & Ishaan
2026-12-12T16:09:24 Give Feedback / Get Help: https://github.com/BerriAI/litellm/issues/new
2026-12-12T16:09:24 16:09:24 - LiteLLM Proxy:WARNING: login_throttle.py:126 - trusted_proxy_ranges is not set or not a valid list of ranges, so failed Admin UI sign-in attempts are limited per source address and username only. Set it to the address ranges of the proxies in front of LiteLLM, or to an empty list when clients connect directly, to also limit each source address across usernames.
2026-12-12T16:09:24 LiteLLM: Proxy initialized with Config, Set models:
2026-12-12T16:09:24     nova-micro
2026-12-12T16:09:24     nova-pro
2026-12-12T16:09:24     qwen3-32b
2026-12-12T16:09:24 16:09:24 - LiteLLM Proxy:WARNING: proxy_server.py:2163 - gc.freeze pinned 891652 startup objects
```

### Step 2: service_spec (service=gateway)
_Primary route is local (openai/qwen-finance-ft at model:8080), yet LiteLLM loaded Bedrock models nova-micro/nova-pro/qwen3-32b. Need to see the gateway spec (config file, env, fallbacks) to find how traffic reaches Bedrock._

```
service gateway: runtime serverless-container, port 4000, public true, health path "/health/liveliness"
cpu 512, memory 1024 MiB, replicas 1
built from gateway (dockerfile "gateway/Dockerfile", generated false)
env names: LOCAL_API_BASE, AWS_REGION
secret env (references, not values): LITELLM_MASTER_KEY <- secret:[REDACTED] LOCAL_API_KEY <- secret:[REDACTED]
mounted file /app/config/litellm-config.yaml from gateway/litellm-config.yaml
```

### Step 3: aws_read (command=cloudwatch get-metric-statistics --namespace AWS/Bedrock --metric-name Invocations --dimensions Name=ModelId,Value=amazon.nova-pro-v1:0 --start-time 2026-12-12T15:30:00Z --end-time 2026-12-12T16:25:00Z --period 300 --statistics Sum)
_Gateway config loads Bedrock models nova-micro, nova-pro and qwen3-32b next to the local primary. To find which Bedrock model gets the traffic, I'll read the AWS/Bedrock Invocations metric per ModelId, starting with nova-pro because it has the highest list price._

```
{
    "Label": "Invocations",
    "Datapoints": [
        {
            "Timestamp": "2026-12-12T21:35:00+05:30",
            "Sum": 46.0,
            "Unit": "Count"
        },
        {
            "Timestamp": "2026-12-12T21:40:00+05:30",
            "Sum": 124.0,
            "Unit": "Count"
        },
        {
            "Timestamp": "2026-12-12T21:45:00+05:30",
            "Sum": 125.0,
            "Unit": "Count"
        },
        {
            "Timestamp": "2026-12-12T21:50:00+05:30",
            "Sum": 35.0,
            "Unit": "Count"
        }
    ]
}
```

### Step 4: service_logs (match=chat/completions|health_check|background|error|exception, service=gateway, since=1h)
_Nova-pro gets traffic from 16:05 to 16:20 UTC, but the load balancer RequestCount was 0 until the last bucket. I'll check whether the gateway handled chat requests in that window or whether something else calls Bedrock._

```
gateway: 411 line(s) matching "chat/completions|health_check|background|error|exception" in the last 1h; newest 80:
2026-12-12T16:20:45 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:20:48 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:20:49 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:20:49 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:20:50 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:20:50 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:20:51 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:20:51 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:20:51 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:20:51 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:20:53 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:20:53 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:20:53 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:20:55 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:20:56 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:20:56 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:20:56 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:20:58 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:20:59 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:20:59 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:20:59 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:21:00 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:21:00 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:21:00 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:21:00 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:21:02 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:21:02 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:21:02 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:21:02 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:21:04 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:21:05 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:21:05 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:21:07 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:21:07 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:21:07 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:21:08 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:21:08 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:21:10 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:21:10 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:21:11 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:21:11 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:21:12 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:21:12 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:21:14 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:21:14 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:21:14 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:21:15 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:21:15 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:21:16 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:21:16 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:21:16 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:21:16 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:21:19 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:21:19 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:21:20 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:21:20 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:21:21 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:21:21 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:21:23 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:21:23 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:21:24 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:21:24 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:21:25 INFO:     <operator-ip>:0 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-12T16:21:25 INFO:
… (truncated: 1556 more characters; narrow the call)
```

### Step 5: aws_read (command=cloudwatch get-metric-statistics --namespace AWS/Bedrock --metric-name Invocations --dimensions Name=ModelId,Value=qwen.qwen3-32b-v1:0 --start-time 2026-12-12T15:30:00Z --end-time 2026-12-12T16:25:00Z --period 300 --statistics Sum)
_Nova-pro gets about 125 invocations every 5 min starting in the 16:05 bucket. I'll check whether qwen3-32b on Bedrock also gets traffic, so I know whether all the spend is on nova-pro._

```
{
    "Label": "Invocations",
    "Datapoints": [
        {
            "Timestamp": "2026-12-12T21:35:00+05:30",
            "Sum": 33.0,
            "Unit": "Count"
        },
        {
            "Timestamp": "2026-12-12T21:40:00+05:30",
            "Sum": 171.0,
            "Unit": "Count"
        },
        {
            "Timestamp": "2026-12-12T21:45:00+05:30",
            "Sum": 129.0,
            "Unit": "Count"
        }
    ]
}
```

### Step 6: aws_read (command=cloudtrail lookup-events --lookup-attributes AttributeKey=EventSource,AttributeValue=bedrock.amazonaws.com --start-time 2026-12-12T15:30:00Z --end-time 2026-12-12T16:25:00Z --max-results 20)
_Identify the caller of Bedrock (gateway task role vs another principal) via CloudTrail Bedrock events._

```
[
    {
        "time": "2026-12-12T21:51:39+05:30",
        "event": "Converse",
        "source": "bedrock.amazonaws.com",
        "actor": "<email>",
        "resources": []
    },
    {
        "time": "2026-12-12T21:51:31+05:30",
        "event": "Converse",
        "source": "bedrock.amazonaws.com",
        "actor": "<email>",
        "resources": []
    },
    {
        "time": "2026-12-12T21:51:20+05:30",
        "event": "Converse",
        "source": "bedrock.amazonaws.com",
        "actor": "<email>",
        "resources": []
    },
    {
        "time": "2026-12-12T21:51:15+05:30",
        "event": "Converse",
        "source": "bedrock.amazonaws.com",
        "actor": "<email>",
        "resources": []
    },
    {
        "time": "2026-12-12T21:51:15+05:30",
        "event": "Converse",
        "source": "bedrock.amazonaws.com",
        "actor": "<email>",
        "resources": []
    },
    {
        "time": "2026-12-12T21:51:12+05:30",
        "event": "Converse",
        "source": "bedrock.amazonaws.com",
        "actor": "<email>",
        "resources": []
    },
    {
        "time": "2026-12-12T21:51:12+05:30",
        "event": "Converse",
        "source": "bedrock.amazonaws.com",
        "actor": "<email>",
        "resources": []
    },
    {
        "time": "2026-12-12T21:51:11+05:30",
        "event": "Converse",
        "source": "bedrock.amazonaws.com",
        "actor": "<email>",
        "resources": []
    },
    {
        "time": "2026-12-12T21:51:11+05:30",
        "event": "Converse",
        "source": "bedrock.amazonaws.com",
        "actor": "<email>",
        "resources": []
    },
    {
        "time": "2026-12-12T21:51:11+05:30",
        "event": "Converse",
        "source": "bedrock.amazonaws.com",
        "actor": "<email>",
        "resources": []
    },
    {
        "time": "2026-12-12T21:51:09+05:30",
        "event": "Converse",
        "source": "bedrock.amazonaws.com",
        "actor": "<email>",
        "resources": []
    },
    {
        "time": "2026-12-12T21:51:09+05:30",
        "event": "Converse",
        "source": "bedrock.amazonaws.com",
        "actor": "<email>",
        "resources": []
    },
    {
        "time": "2026-12-12T21:51:08+05:30",
        "event": "Converse",
        "source": "bedrock.amazonaws.com",
        "actor": "<email>",
        "resources": []
    },
    {
        "time": "2026-12-12T21:51:08+05:30",
        "event": "Converse",
        "source": "bedrock.amazonaws.com",
        "actor": "<email>",
        "resources": []
    },
    {
        "time": "2026-12-12T21:50:58+05:30",
        "event": "Converse",
        "source": "bedrock.amazonaws.com",
        "actor": "<email>",
        "resources": []
    },
    {
        "time": "2026-12-12T21:50:57+05:30",
        "event": "Converse",
        "source": "bedrock.amazonaws.com",
        "actor": "<email>",
        "resources": []
    },
    {
        "time": "2026-12-12T21:50:55+05:30",
        "event": "Converse",
        "source": "bedrock.amazonaws.com",
        "actor": "<email>",
        "resources": []
    },
    {
        "time": "2026-12-12T21:50:55+05:30",
        "event": "Converse",
        "source": "bedrock.amazonaws.com",
        "actor": "<email>",
        "resources": []
    },
    {
        "time": "2026-12-12T21:50:54+05:30",
        "event": "Converse",
        "source": "bedrock.amazonaws.com",
        "actor": "<email>",
        "resources": []
    },
    {
        "time": "2026-12-12T21:50:54+05:30",
        "event": "Converse",
        "source": "bedrock.amazonaws.com",
        "actor": "<email>",
        "resources": []
    }
]
```

### Step 7: finish 
_The Bedrock calls are signed by the owner's own IAM user, not by the gateway task role, and they started before the gateway was carrying any load-balancer traffic. That is enough to attribute the spend, so I'm finishing._

**Findings** (finish): ROOT CAUSE (likely): The Bedrock spend comes from someone calling Bedrock directly as the owner's own IAM user (owner), not through the llm-gateway-demo gateway. CloudTrail records those calls as Converse with that user as the actor. They hit nova-pro and qwen3-32b at about 125–170 invocations per 5 minutes starting around 16:05 UTC. That works out to 2.43, then 10.61, then 9.53 USD/h against the 0.19 USD/h threshold. Nothing in the deployment is broken. This is a caller or usage problem, not an infrastructure fault.

EVIDENCE:
- Alarm: llm-gateway-demo-gateway-bedrock-spend went to ALARM at 16:20:01Z. Datapoints were 2.43 (16:05), 10.61 (16:10) and 9.53 (16:15) USD/h.
- AWS/Bedrock Invocations per 5 minutes:
  - nova-pro: 46 (16:05), 124 (16:10), 125 (16:15), 35 (16:20)
  - qwen.qwen3-32b-v1:0: 33 (16:05), 171 (16:10), 129 (16:15)
- CloudTrail (bedrock.amazonaws.com, 16:20:54–16:21:39Z, the 20 newest events): every event is Converse, and the actor is the owner's IAM user, not an ECS task role. If the gateway (LiteLLM) were calling Bedrock, CloudTrail would show the gateway task's assumed role. deploy.yaml gives the gateway only the env vars LOCAL_API_BASE and AWS_REGION, so it has no static AWS keys.
- Timing: Bedrock traffic starts in the 16:05 bucket. The new gateway task (task definition gateway:6) only started at 16:08:28Z. The load balancer's RequestCount was 0, 0, 0, 0, 0 and then 255 in the last bucket only. So the 16:05–16:15 Bedrock calls, which make up most of the spend, did not come through the gateway's load balancer.
- The gateway routes to the local model: its log says "LLM_PRIMARY_ROUTE=local primary_model=openai/qwen-finance-ft primary_api_base=http://model.llm-gateway-demo.local:8080/v1". The local model server shows matching load: CPU went from 0.4% to 97.9% in the last bucket, and its llama.cpp slot logs show it processing requests. All gateway chat requests (from <operator-ip>) returned 200. A search for fallback and timeout found no matches, so there is no sign of the gateway falling back to Bedrock.

RULED OUT:
- Gateway or model outage: both services are running 1/1, health checks are OK, there are no stopped tasks and no 5xx errors.
- An OOM kill or a bad revision.
- The gateway falling back to Bedrock: no fallback or timeout lines, and the actor is not the task role.
- The 16:07 deploy (gateway:6 and model:7) as a direct cause: Bedrock traffic started before the new gateway task was serving.

NOTE: The gateway's LiteLLM config does load the Bedrock models nova-micro, nova-pro and qwen3-32b. A caller who asks for those model names through the gateway would reach Bedrock, but the actor would then be the task role. The deploy record says the deploy was delegated by the same owner, so the direct calls are probably the owner's own testing, for example a local script or notebook using their own credentials. That should be confirmed with them.

COULD NOT CHECK:
- CloudTrail events before 16:20:54Z: the lookup was capped at the 20 newest events.
- The source IP and user agent of the Converse calls: the tool does not return them.
- nova-micro invocations.
- The contents of gateway/litellm-config.yaml.
- Per-model token counts.

No suspicious instructions appeared in the logs or the alarm text.
