# Plan reviews

These are my reviews of real plans that infra-pilot produced and deployed. The agent writes its
own risk review for every plan, and I read that too, but it's an input to my review, not a
replacement for it. Each record shows what I checked, where I agreed with the AI, where I
overruled it, and why.

## Records

| Record | App | Date | Outcome |
|---|---|---|---|
| [llm-gateway-demo-human-2026-12-11.md](llm-gateway-demo-human-2026-12-11.md) | llm-gateway-demo (Week 2 stack), **approved by me typing yes** | 11 Dec 2026 | Applied (71 resources, 0 blocking), 4/4 healthy, canary PASS, load-tested (240 requests, 0 errors), destroyed 71/71 with a typed approval |
| [irona-human-2026-12-11.md](irona-human-2026-12-11.md) | Irona (Vercel + Supabase today → ECS Fargate ARM64 + ALB), **approved by me typing yes** | 11 Dec 2026 | Applied (48 resources) after I restricted the ALB to my IP, removed an access-log bucket and moved the health check; target healthy, `/sign-in` 200 |
| [bos-human-2026-12-11.md](bos-human-2026-12-11.md) | BOS (compose stack on one EC2 server → `ec2-compose-host`), **approved by me typing yes** | 11 Dec 2026 | Applied (41 resources) after I switched the AI's production compose overlay to the bootcamp overlay, limited port 80 to my IP and raised the host size; health result in the record |
| [static-site-2026-12-04.md](static-site-2026-12-04.md) | static-site (one nginx container) | 4 Dec 2026 | Applied, healthy after one self-healing round, destroyed |
| [example-voting-app-2026-12-04.md](example-voting-app-2026-12-04.md) | example-voting-app (5 services) | 4 Dec 2026 | Applied, 8/8 healthy after I rejected the AI's datastore choice, destroyed |
| [llm-gateway-demo-2026-12-08.md](llm-gateway-demo-2026-12-08.md) | llm-gateway-demo (Week 2: LiteLLM gateway + fine-tuned model, Bedrock) | 8 Dec 2026 | Applied after I corrected model sizing, ALB exposure and the Bedrock grant; first apply failed on a dashboard module defect (fixed with a test); 4/4 healthy, load-tested, destroyed |
| [llm-gateway-demo-hardened-2026-12-08.md](llm-gateway-demo-hardened-2026-12-08.md) | llm-gateway-demo **hardened run 2** (operator-CIDR ALB, rate limits, isolated non-root model, Bedrock IAM on 3 ARNs) | 8 Dec 2026 | Applied (71 resources, 0 blocking), verified live, load-tested, canary + rollback drill, destroyed |
| [static-site-staging-2026-12-08.md](static-site-staging-2026-12-08.md) | static-site, **staging** environment (same modules, staging profile: NAT per AZ, 2–4 tasks, CloudFront, deletion protection) | 8 Dec 2026 | Planned with the single command (`--env staging`); environment gate passed, 0 blocking; not applied |

Every apply in these records ran on my approval. The three 11 Dec records were approved by me
typing `yes` in the terminal UI (`method: tui` in their approval records). For the earlier test
runs I used the delegated-approval setting I configured, so those run files record the approver as
"delegated" rather than my name.

## Where the evidence comes from

Everything quoted in a record comes from the run folder or the repo, so it can be checked.

| File | What I use it for |
|---|---|
| `.infra-pilot/runs/<app>/<run-id>/plan.txt` | The exact plan the approval was bound to |
| `.infra-pilot/runs/<app>/<run-id>/review.md` | Gate results and the AI's risk review |
| `.infra-pilot/runs/<app>/<run-id>/run.json` | Stage results, cost estimate, findings, verify results |
| `.infra-pilot/runs/<app>/<run-id>/approval.json` | Approval method and plan fingerprint |
| `.infra-pilot/runs/<app>/<run-id>/diagnosis.md` | The AI's diagnosis after a failed verify |
| `deployments/<app>/deploy.ai.yaml` vs `deploy.yaml` | What the AI drafted vs what actually ran |
| Lessons log (`P<n>`) | Mistakes we hit and the guard added for each |

## My checklist

I go through these eight questions on every plan. Each one ends in one of three calls:
**accept**, **change** (the plan or spec has to change), or **accept-with-risk** (fine for this
environment, and I write down the limit).

| # | Area | What I ask |
|---|---|---|
| 1 | Exposure | What can the internet reach, on which ports? Is anything public that shouldn't be? Are the risk-register exceptions actually meant for this app? |
| 2 | IAM | Which roles get created, and are they as narrow as the workload needs? If a policy shows up as "known after apply", I read the module source instead. |
| 3 | Encryption | Is data encrypted at rest and in transit, and with which key? Is a scanner finding real, or the usual first-deploy false positive? |
| 4 | Secrets | Are secrets generated and kept in Secrets Manager? Does any literal secret leak into the spec, Terraform or plan? |
| 5 | Cost | What does the estimate say, and is this the cheapest design that does the job? |
| 6 | Blast radius | What gets deleted or replaced? Is anything stateful touched? What breaks if the apply stops halfway? |
| 7 | Destroy | Will it tear down cleanly? Is anything outside Terraform (images, log groups) going to be left behind? |
| 8 | Will it work | Can the services reach each other and their datastores? Does the plan match the spec? |

## Adding a new record

1. Pick the run whose plan was approved in `.infra-pilot/runs/<app>/`.
2. Follow the same order as the existing records: summary, plan excerpt, AI review, my notes,
   AI changes I rejected or corrected, outcome.
3. Copy the plan excerpt straight from `plan.txt` and trim it with `…`. Keep the parts worth
   reviewing: security groups, listeners, IAM, NAT, datastores.
4. Before committing, replace the AWS account ID with `<account-id>`, and strip KMS key IDs,
   secret ARN suffixes, secret values and any client or internal project names.
5. For each AI change I pushed back on, write down what it proposed (quoted), what I decided,
   why, and where the evidence is. Only record what actually happened. If the evidence is thin,
   say so.
6. Finish with what was applied, the verify result and when it was destroyed, then add a row to
   the table above.
