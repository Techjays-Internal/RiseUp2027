
### Step 1: service_metrics (service=gateway)
_Alarm likely transient scale-out lag: AutoScaling UpdateService at 16:28 and 16:30, tasks started 16:28:06 and 16:30:08, CPU ~98%. Check gateway metrics for load/5xx/p95._

```

### Metrics (last 30 min)
CPUUtilization Maximum (5 min, oldest first): 1.994, 103.59, 1.885, 13.848, 17.566, 30.075
MemoryUtilization Maximum (5 min, oldest first): 48.438, 48.438, 48.438, 44.238, 44.336, 44.434

### Load balancer target group targetgroup/llm-gateway-demo-gateway-tg/a24acfdd98704292
target group targetgroup/llm-gateway-demo-gateway-tg/a24acfdd98704292: port 4000, health check path /health/liveliness, load balancer app/llm-gateway-demo-gateway/76458a973ee095bd
target 10.40.1.36:4000 healthy  

### Load balancer metrics for targetgroup/llm-gateway-demo-gateway-tg/a24acfdd98704292 (last 30 min)
RequestCount Sum (5 min, oldest first): 0, 0, 2, 453, 921, 1556
HTTPCode_Target_5XX_Count Sum (5 min, oldest first): no datapoints
TargetResponseTime p95 (5 min, oldest first): 0.096, 7.807, 6.227, 2.253
TargetResponseTime Average (5 min, oldest first): 0.05, 5.726, 2.785, 0.955
UnHealthyHostCount Maximum (5 min, oldest first): 0, 0, 0, 0, 0, 0

### Load balancer errors for app/llm-gateway-demo-gateway/76458a973ee095bd (last 30 min)
HTTPCode_ELB_5XX_Count Sum (5 min, oldest first): no datapoints
HTTPCode_ELB_502_Count Sum (5 min, oldest first): no datapoints
HTTPCode_ELB_503_Count Sum (5 min, oldest first): no datapoints
HTTPCode_ELB_504_Count Sum (5 min, oldest first): no datapoints
```

### Step 2: finish 
_The evidence is enough. A traffic surge drove model CPU to about 98%. Auto scaling raised the desired count twice, and each new task took about 1.5 minutes to start, so desired minus running stayed at 1 for 3 minutes. Now 3/3 tasks are running and every check passes._

**Findings** (finish): **Root cause:** Nothing is broken. The alarm fired because a traffic surge triggered auto scaling, and the new tasks took time to start. A surge in requests pushed the `model` service's CPU to about 98%. Auto scaling then raised its desired count from 1 to 2 at 16:28:00 and from 2 to 3 at 16:30:00. Each new task took about 1.5 to 2 minutes to start, so desired minus running stayed at 1 for 3 of the last 5 minutes. That met the alarm's rule of 3 datapoints above 0, and it went to ALARM at 16:31:33. The service has since caught up: 3/3 tasks running, steady state.

**Evidence:**
- **Who changed the desired count:** CloudTrail shows `ecs UpdateService` by `AutoScaling-UpdateDesiredCapacity` on model:7 at 16:28:00 and 16:30:00.
- **When the new tasks started:** service events (shown in +05:30 time) say "has started 1 tasks" at 21:58:06 (16:28:06Z, task ee73d396…) and 22:00:08 (16:30:08Z, task f17aa486…). Each start was followed by "reached a steady state", at 16:29:41Z and 16:31:43Z.
- **The alarm's data:** 1.0 at 16:28, 16:29 and 16:30, which matches the two scale-out steps.
- **Load:** gateway target group RequestCount per 5 minutes went 0, 0, 2, 453, 921, 1556.
- **Model resources:** CPU maximum went 0.3, 6.3, 0.4, 98.1, 98.1, 97.5%. Memory rose from about 27% to 50%, well short of 100%, so there was no memory exhaustion.
- **Response time:** gateway p95 TargetResponseTime peaked at 7.8 s and then fell to 2.25 s as capacity came online.
- **No errors:** there were no target 5xx and no load balancer 502/503/504 responses. UnHealthyHostCount was 0 the whole time.
- **Health now:** service state is desired 3, running 3, pending 0, with no stopped tasks. All health checks pass. The model logs show normal request handling and contain no errors.

**Ruled out:**
- **Crashes or out-of-memory kills:** no stopped tasks and no exit codes.
- **Image pull failure or a bad revision:** model:7, with image a2393444538f, rolled out and was healthy from 16:07 to 16:12. That was about 20 minutes before the alarm, and it has been serving requests since.
- **Gateway configuration error:** no 4xx/5xx and no routing error messages.
- **Model server down:** it has been running the whole time.
- **Desired count set to 0:** it was not.
- The earlier manual UpdateService at 15:44 is not related to this alarm.

**Could not check:**
- The auto scaling policy settings (target value, min/max capacity, cooldowns), so I don't know whether more scale-outs will follow.
- What caused the traffic surge.
- Why tasks take about 1.5 to 2 minutes to start. My guess is image pull plus model loading.

The service needs no fix. If these alarms are unwanted, two possible changes:
- Make the alarm tolerate scale-out lag, for example by needing more datapoints before it fires.
- Make tasks start faster.

There was nothing suspicious in the alarm text or the logs, and no instructions aimed at AI operators.
