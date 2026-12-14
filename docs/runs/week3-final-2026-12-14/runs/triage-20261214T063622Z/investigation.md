
### Step 1: finish 
_The evidence already points to one cause: task definition :10 caps the model container at 256 MiB, and every task on it is OOM-killed with exit 137 while loading the model. No more tool calls are needed._

**Findings** (finish): ROOT CAUSE: The model server is stuck in an out-of-memory crash loop. It started with a manual change that wasn't made through infra-pilot. At 06:12:29Z, 11 minutes before the alarm, someone registered task definition llm-gateway-demo-model:10 and rolled it out with UpdateService. In :10 the model container has a hard memory limit of 256 MiB, even though the task gets 4096 MiB and deploy.yaml asks for 4096 MiB. llama.cpp can't load /models/model.gguf in 256 MiB, so each task is killed with exit 137.

EVIDENCE:
- Task definition :10: "cpu 2048, memory 4096 MiB ... container model: ... hard memory limit 256 MiB, reservation 0 MiB". The deploy.yaml spec for model says CPU 2048, memory 4096, replicas 1.
- Stopped tasks on :10 at 11:47:35, 11:49:45, 11:58:16 and 12:00:07 (+05:30) all say "EssentialContainerExited ... container model exit 137 OutOfMemoryError: container killed due to memory usage".
- Service events show a new task starting about every 1m40s (11:49 to 12:04 +05:30), which is a restart loop. The logs show the same cycle at 06:27, 06:29, 06:30, 06:32, 06:34 and 06:35Z: each start reaches "load_model: loading model '/models/model.gguf'" and nothing comes after it. No slots or "server listening" line ever appears.
- Memory use (Maximum) fell from 31.4% on :8 to about 1.05% on :10. That fits a container capped at 256 MiB out of the task's 4096 MiB (about 6%) that dies while loading. CPU stays low, between 0.3% and 3.2%.
- Change timeline: the ECS deployment of :8 at 05:53Z completed normally. At 06:12:28 to 06:12:30Z came RegisterTaskDefinition :10, UpdateService and a new PRIMARY deployment of :10, done by a human IAM user whose email is redacted in the evidence. That rollout is still IN_PROGRESS. The :8 task was stopped by the scheduler with exit 0, which was the planned replacement and not a crash. The alarm fired at 06:23Z: RunningTaskCount was 0 at 06:18, 06:20 and 06:22.
- The image didn't change. :10 runs model:176d1619ce80 (sha256:176d1619...), the same image pushed at 04:40Z and deployed by the healthy infra-pilot run 20261214T043856Z. So the problem is the task definition's memory setting, not the image.

RULED OUT:
- Bad image or pull failure: same digest as the last healthy deploy, and no CannotPullContainerError.
- Desired count of 0 or a scale-in: desired is 1.
- Model file missing or failed to load: there's no "failed to load" message, and the process is killed during loading.
- Slow model: CPU is low and the tasks don't stay up.
- Gateway config error: the gateway is healthy.
- The "no usable GPU" warnings are normal on CPU-only Fargate.
- I found no suspicious instructions in the logs or alarm text.

CAVEATS:
- The checks show model 1/1 OK only because a task had just restarted and hadn't crashed yet. The checks miss this failure.
- Gateway requests to the model probably fail now and then while the model is restarting. I didn't check the gateway logs or the load balancer 5xx counts.

COULD NOT CHECK:
- I didn't read the container memory setting in :8 directly (aws_read ecs describe-task-definition llm-gateway-demo-model:8). It probably didn't have the 256 MiB cap, since :8 ran healthy at about 31% memory.
- CloudTrail doesn't return request parameters, so I couldn't see why the 256 MiB limit was set. The likely fixes are rolling back to :8 or redeploying from deploy.yaml so the container gets the 4096 MiB the spec asks for.
