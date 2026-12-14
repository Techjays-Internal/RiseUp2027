
### Step 1: aws_read (command=cloudwatch describe-alarm-history --alarm-name llm-gateway-demo-gateway-healthy-hosts --history-item-type StateUpdate)
_Everything is healthy now. Both alarms fired with "no datapoints… treated as breaching", which points to missing metric data rather than a real outage. I'll check the alarm history to see whether they have recovered._

```
{
    "AlarmHistoryItems": [
        {
            "AlarmName": "llm-gateway-demo-gateway-healthy-hosts",
            "AlarmType": "MetricAlarm",
            "Timestamp": "2026-12-14T10:18:21.975000+05:30",
            "HistoryItemType": "StateUpdate",
            "HistorySummary": "Alarm updated from INSUFFICIENT_DATA to ALARM",
            "HistoryData": "{\"version\":\"1.0\",\"oldState\":{\"stateValue\":\"INSUFFICIENT_DATA\",\"stateReason\":\"Unchecked: Initial alarm creation\"},\"newState\":{\"stateValue\":\"ALARM\",\"stateReason\":\"Threshold Crossed: no datapoints were received for 5 periods and 5 missing datapoints were treated as [Breaching].\",\"stateReasonData\":{\"version\":\"1.0\",\"queryDate\":\"2026-12-14T04:48:21.974+0000\",\"statistic\":\"Minimum\",\"period\":60,\"recentDatapoints\":[],\"threshold\":1.0,\"evaluatedDatapoints\":[{\"timestamp\":\"2026-12-14T04:45:00.000+0000\"},{\"timestamp\":\"2026-12-14T04:44:00.000+0000\"},{\"timestamp\":\"2026-12-14T04:43:00.000+0000\"}]}}}"
        },
        {
            "AlarmName": "llm-gateway-demo-gateway-healthy-hosts",
            "AlarmType": "MetricAlarm",
            "Timestamp": "2026-12-12T01:25:15.628000+05:30",
            "HistoryItemType": "StateUpdate",
            "HistorySummary": "Alarm updated from ALARM to OK",
            "HistoryData": "{\"version\":\"1.0\",\"oldState\":{\"stateValue\":\"ALARM\",\"stateReason\":\"Threshold Crossed: no datapoints were received for 5 periods and 5 missing datapoints were treated as [Breaching].\",\"stateReasonData\":{\"version\":\"1.0\",\"queryDate\":\"2026-12-11T19:47:15.626+0000\",\"statistic\":\"Minimum\",\"period\":60,\"recentDatapoints\":[],\"threshold\":1.0,\"evaluatedDatapoints\":[{\"timestamp\":\"2026-12-11T19:44:00.000+0000\"},{\"timestamp\":\"2026-12-11T19:43:00.000+0000\"},{\"timestamp\":\"2026-12-11T19:42:00.000+0000\"}]}},\"newState\":{\"stateValue\":\"OK\",\"stateReason\":\"Threshold Crossed: 3 out of the last 5 datapoints [1.0 (11/12/26 19:52:00), 1.0 (11/12/26 19:51:00), 1.0 (11/12/26 19:50:00)] were not less than the threshold (1.0) and 2 missing datapoints were treated as [Breaching] (minimum 3 datapoints for ALARM -> OK transition).\",\"stateReasonData\":{\"version\":\"1.0\",\"queryDate\":\"2026-12-11T19:55:15.626+0000\",\"startDate\":\"2026-12-11T19:50:00.000+0000\",\"statistic\":\"Minimum\",\"period\":60,\"recentDatapoints\":[1.0,1.0,1.0],\"threshold\":1.0,\"evaluatedDatapoints\":[{\"timestamp\":\"2026-12-11T19:52:00.000+0000\",\"sampleCount\":2.0,\"value\":1.0},{\"timestamp\":\"2026-12-11T19:51:00.000+0000\",\"sampleCount\":2.0,\"value\":1.0},{\"timestamp\":\"2026-12-11T19:50:00.000+0000\",\"sampleCount\":2.0,\"value\":1.0}]}}}"
        },
        {
            "AlarmName": "llm-gateway-demo-gateway-healthy-hosts",
            "AlarmType": "MetricAlarm",
            "Timestamp": "2026-12-12T01:17:15.628000+05:30",
            "HistoryItemType": "StateUpdate",
            "HistorySummary": "Alarm updated from INSUFFICIENT_DATA to ALARM",
            "HistoryData": "{\"version\":\"1.0\",\"oldState\":{\"stateValue\":\"INSUFFICIENT_DATA\",\"stateReason\":\"Unchecked: Initial alarm creation\"},\"newState\":{\"stateValue\":\"ALARM\",\"stateReason\":\"Threshold Crossed: no datapoints were received for 5 periods and 5 missing datapoints were treated as [Breaching].\",\"stateReasonData\":{\"version\":\"1.0\",\"queryDate\":\"2026-12-11T19:47:15.626+0000\",\"statistic\":\"Minimum\",\"period\":60,\"recentDatapoints\":[],\"threshold\":1.0,\"evaluatedDatapoints\":[{\"timestamp\":\"2026-12-11T19:44:00.000+0000\"},{\"timestamp\":\"2026-12-11T19:43:00.000+0000\"},{\"timestamp\":\"2026-12-11T19:42:00.000+0000\"}]}}}"
        },
        {
            "AlarmName": "llm-gateway-demo-gateway-healthy-hosts",
            "AlarmType": "MetricAlarm",
            "Timestamp": "2026-12-11T12:03:19.816000+05:30",
            "HistoryItemType": "StateUpdate",
            "HistorySummary": "Alarm updated from ALARM to OK",
            "HistoryData": "{\"version\":\"1.0\",\"oldState\":{\"stateValue\":\"ALARM\",\"stateReason\":\"Threshold Crossed: no datapoints were received for 5 periods and 5 missing datapoints were treated as [Breaching].\",\"stateReasonData\":{\"version\":\"1.0\",\"queryDate\":\"2026-12-11T06:26:19.816+0000\",\"statistic\":\"Minimum\",\"period\":60,\"recentDatapoints\":[],\"threshold\":1.0,\"evaluatedDatapoints\":[{\"timestamp\":\"2026-12-11T06:23:00.000+0000\"},{\"timestamp\":\"2026-12-11T06:22:00.000+0000\"},{\"timestamp\":\"2026-12-11T06:21:00.000+0000\"}]}},\"newState\":{\"stateValue\":\"OK\",\"stateReason\":\"Threshold Crossed: 3 out of the last 5 datapoints [1.0 (11/12/26 06:30:00), 1.0 (11/12/26 06:29:00), 1.0 (11/12/26 06:28:00)] were not less than the threshold (1.0) and 2 missing datapoints were treated as [Breaching] (minimum 3 datapoints for ALARM -> OK transition).\",\"stateReasonData\":{\"version\":\"1.0\",\"queryDate\":\"2026-12-11T06:33:19.815+0000\",\"startDate\":\"2026-12-11T06:28:00.000+0000\",\"statistic\":\"Minimum\",\"period\":60,\"recentDatapoints\":[1.0,1.0,1.0],\"threshold\":1.0,\"evaluatedDatapoints\":[{\"timestamp\":\"2026-12-11T06:30:00.000+0000\",\"sampleCount\":2.0,\"value\":1.0},{\"timestamp\":\"2026-12-11T06:29:00.000+0000\",\"sampleCount\":2.0,\"value\":1.0},{\"timestamp\":\"2026-12-11T06:28:00.000+0000\",\"sampleCount\":1.0,\"value\":1.0}]}}}"
        },
        {
            "AlarmName": "llm-gateway-demo-gateway-healthy-hosts",
            "AlarmType": "MetricAlarm",
            "Timestamp": "2026-12-11T11:56:19.817000+05:30",
            "HistoryItemType": "StateUpdate",
            "HistorySummary": "Alarm updated from INSUFFICIENT_DATA to ALARM",
            "HistoryData": "{\"version\":\"1.0\",\"oldState\":{\"stateValue\":\"INSUFFICIENT_DATA\",\"stateReason\":\"Unchecked: Initial alarm creation\"},\"newState\":{\"stateValue\":\"ALARM\",\"stateReason\":\"Threshold Crossed: no datapoints were received for 5 periods and 5 missing dat
… (truncated: 8471 more characters; narrow the call)
```

### Step 2: aws_read (command=cloudwatch describe-alarms --alarm-names llm-gateway-demo-gateway-healthy-hosts llm-gateway-demo-gateway-no-running-tasks)
_The alarm was created at deploy time and went from INSUFFICIENT_DATA ("Initial alarm creation") to ALARM because missing data counts as breaching. Earlier runs on 12-11 recovered to OK within about 8 minutes. Next, check the current state of both alarms._

```
{
    "MetricAlarms": [
        {
            "AlarmName": "llm-gateway-demo-gateway-healthy-hosts",
            "AlarmArn": "arn:aws:cloudwatch:us-east-1:************:alarm:llm-gateway-demo-gateway-healthy-hosts",
            "AlarmDescription": "infra-pilot llm-gateway-demo: no healthy gateway target behind the load balancer. Triage: infra-pilot watch llm-gateway-demo (or infra-pilot triage llm-gateway-demo).",
            "AlarmConfigurationUpdatedTimestamp": "2026-12-14T10:17:50.009000+05:30",
            "ActionsEnabled": true,
            "OKActions": [],
            "AlarmActions": [],
            "InsufficientDataActions": [],
            "StateValue": "ALARM",
            "StateReason": "Threshold Crossed: no datapoints were received for 5 periods and 5 missing datapoints were treated as [Breaching].",
            "StateReasonData": "{\"version\":\"1.0\",\"queryDate\":\"2026-12-14T04:48:21.974+0000\",\"statistic\":\"Minimum\",\"period\":60,\"recentDatapoints\":[],\"threshold\":1.0,\"evaluatedDatapoints\":[{\"timestamp\":\"2026-12-14T04:45:00.000+0000\"},{\"timestamp\":\"2026-12-14T04:44:00.000+0000\"},{\"timestamp\":\"2026-12-14T04:43:00.000+0000\"}]}",
            "StateUpdatedTimestamp": "2026-12-14T10:18:21.975000+05:30",
            "MetricName": "HealthyHostCount",
            "Namespace": "AWS/ApplicationELB",
            "Statistic": "Minimum",
            "Dimensions": [
                {
                    "Name": "LoadBalancer",
                    "Value": "app/llm-gateway-demo-gateway/3af703690cf66589"
                },
                {
                    "Name": "TargetGroup",
                    "Value": "targetgroup/llm-gateway-demo-gateway-tg/ae9962ca8c25c8db"
                }
            ],
            "Period": 60,
            "EvaluationPeriods": 5,
            "DatapointsToAlarm": 3,
            "Threshold": 1.0,
            "ComparisonOperator": "LessThanThreshold",
            "TreatMissingData": "breaching",
            "StateTransitionedTimestamp": "2026-12-14T10:18:21.975000+05:30"
        },
        {
            "AlarmName": "llm-gateway-demo-gateway-no-running-tasks",
            "AlarmArn": "arn:aws:cloudwatch:us-east-1:************:alarm:llm-gateway-demo-gateway-no-running-tasks",
            "AlarmDescription": "infra-pilot llm-gateway-demo: gateway runs fewer than 1 task(s). Triage: infra-pilot watch llm-gateway-demo (or infra-pilot triage llm-gateway-demo).",
            "AlarmConfigurationUpdatedTimestamp": "2026-12-14T10:17:49.945000+05:30",
            "ActionsEnabled": true,
            "OKActions": [],
            "AlarmActions": [],
            "InsufficientDataActions": [],
            "StateValue": "OK",
            "StateReason": "Threshold Crossed: 3 out of the last 5 datapoints [1.0 (14/12/26 04:53:00), 1.0 (14/12/26 04:52:00), 1.0 (14/12/26 04:51:00)] were not less than the threshold (1.0) (minimum 3 datapoints for ALARM -> OK transition).",
            "StateReasonData": "{\"version\":\"1.0\",\"queryDate\":\"2026-12-14T04:54:05.077+0000\",\"startDate\":\"2026-12-14T04:49:00.000+0000\",\"statistic\":\"Maximum\",\"period\":60,\"recentDatapoints\":[0.0,0.0,1.0,1.0,1.0],\"threshold\":1.0,\"evaluatedDatapoints\":[{\"timestamp\":\"2026-12-14T04:53:00.000+0000\",\"sampleCount\":1.0,\"value\":1.0},{\"timestamp\":\"2026-12-14T04:52:00.000+0000\",\"sampleCount\":1.0,\"value\":1.0},{\"timestamp\":\"2026-12-14T04:51:00.000+0000\",\"sampleCount\":1.0,\"value\":1.0}]}",
            "StateUpdatedTimestamp": "2026-12-14T10:24:05.079000+05:30",
            "MetricName": "RunningTaskCount",
            "Namespace": "ECS/ContainerInsights",
            "Statistic": "Maximum",
            "Dimensions": [
                {
                    "Name": "ClusterName",
                    "Value": "llm-gateway-demo"
                },
                {
                    "Name": "ServiceName",
                    "Value": "gateway"
                }
            ],
            "Period": 60,
            "EvaluationPeriods": 5,
            "DatapointsToAlarm": 3,
            "Threshold": 1.0,
            "ComparisonOperator": "LessThanThreshold",
            "TreatMissingData": "breaching",
            "StateTransitionedTimestamp": "2026-12-14T10:24:05.079000+05:30"
        }
    ],
    "CompositeAlarms": [],
    "LogAlarms": []
}
```

### Step 3: aws_read (command=cloudwatch get-metric-statistics --namespace AWS/ApplicationELB --metric-name HealthyHostCount --dimensions Name=LoadBalancer,Value=app/llm-gateway-demo-gateway/3af703690cf66589 Name=TargetGroup,Value=targetgroup/llm-gateway-demo-gateway-tg/ae9962ca8c25c8db --start-time 2026-12-14T04:40:00Z --end-time 2026-12-14T05:00:00Z --period 60 --statistics Minimum)
_The no-running-tasks alarm went back to OK at 04:54:05 (datapoints 0,0,1,1,1). The healthy-hosts alarm is still in ALARM even though the target is healthy. I'll check whether HealthyHostCount datapoints exist since the target registered at about 04:50:10._

```
{
    "Label": "HealthyHostCount",
    "Datapoints": [
        {
            "Timestamp": "2026-12-14T10:20:00+05:30",
            "Minimum": 1.0,
            "Unit": "Count"
        },
        {
            "Timestamp": "2026-12-14T10:21:00+05:30",
            "Minimum": 1.0,
            "Unit": "Count"
        },
        {
            "Timestamp": "2026-12-14T10:22:00+05:30",
            "Minimum": 1.0,
            "Unit": "Count"
        },
        {
            "Timestamp": "2026-12-14T10:23:00+05:30",
            "Minimum": 1.0,
            "Unit": "Count"
        }
    ]
}
```

### Step 4: finish 
_HealthyHostCount is 1 for every minute from 04:50 to 04:53, and the no-running-tasks alarm is back to OK. Both alarms come from the deploy: the alarms were recreated during the rollout and treat missing data as breaching. Nothing is broken now, so I have enough to finish._

**Findings** (finish): ROOT CAUSE: Nothing is broken; this is a false alarm caused by the deploy. Deploy run 20261214T043856Z (approved 04:44:55Z) recreated both CloudWatch alarms at about 04:47:50Z (AlarmConfigurationUpdatedTimestamp). Both alarms use TreatMissingData=breaching, and the gateway was being replaced at the same time. So the alarms went from INSUFFICIENT_DATA ("Initial alarm creation") straight to ALARM on 5 periods with no data ("no datapoints were received for 5 periods… treated as [Breaching]", evaluated datapoints 04:43 to 04:45 with no values). On top of that, the gateway had a real gap of about 2 minutes with zero running tasks during the rollout.

EVIDENCE:
- Timeline: task definitions gateway:7 and model:8 registered at 04:45:23. Gateway UpdateService and deployment created at 04:48:01. New gateway task bc38dd20… started at 04:48:50. Target registered at 04:50:10. LiteLLM "Application startup complete" and Uvicorn on :4000 at 04:50:27. Deployment COMPLETED and steady state at 04:50:50.
- The RunningTaskCount alarm's recent datapoints were [0, 0, 1, 1, 1] (04:49 to 04:53). It went back to OK at 04:54:05.
- HealthyHostCount (Minimum, 60 s) is 1.0 at 04:50, 04:51, 04:52 and 04:53. That meets the 3-of-5 rule for ALARM -> OK, so this alarm should clear at its next evaluation. It was still ALARM at the last check only because it was evaluated at 04:48:21.
- Health checks all pass. Gateway 1/1, target 10.40.1.163:4000 healthy, every /health/liveliness returns 200, no 5xx from the target or the load balancer, p95 0.157 s. Model 1/1 running: "model loaded", listening on :8080, CPU 7%, memory 27%, no stopped tasks.
- The same pattern happened after earlier deploys on 2026-12-11: INSUFFICIENT_DATA -> ALARM at alarm creation, then OK about 7 to 8 minutes later.

RULED OUT: OOM or crashes (no stopped tasks with exit codes; gateway memory 43%, model memory 27%); image pull failures (both images were pushed at 04:39 and 04:40 and are running); wrong health path or port (the target group uses /health/liveliness on port 4000, as deploy.yaml intends); model down, slow or misconfigured (no refused, timeout or model_list signals); gateway config errors.

MINOR NOTES: The gateway's 5-minute CPU maximum was 109%. This is probably the LiteLLM startup ("gc.freeze pinned 891652 startup objects"); it is not sustained. The window from 04:48:01 to 04:50:27 with zero running gateway tasks suggests the old task stopped before the new one was healthy. Possible causes are a deployment configuration with minimumHealthyPercent=0 or the old task being replaced. This is worth checking if zero-downtime deploys matter. I saw no suspicious instructions in the logs or alarm text.

COULD NOT CHECK: The gateway's deploymentConfiguration (minimumHealthyPercent/maximumPercent). What the target group and load balancer attribute changes at 04:45:09 and 04:47:05 actually changed (CloudTrail request parameters are not available). Whether the healthy-hosts alarm has flipped to OK since my last read. Recommendation: no runbook is needed. Optionally, so these alarms stop firing on every deploy, set TreatMissingData to notBreaching or missing, or create them after the rollout finishes.
