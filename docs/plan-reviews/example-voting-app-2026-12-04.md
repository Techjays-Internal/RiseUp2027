# Plan review: example-voting-app (dev), 4 Dec 2026

## Summary

| | |
|---|---|
| App | `example-voting-app`: `vote` (Python UI), `result` (Node.js UI), `worker`, Redis, PostgreSQL |
| Environment | dev, real AWS (`<account-id>`, us-east-1) |
| Runs | `20261204T090932Z` first plan (managed datastores) · `20261204T092846Z` corrected plan (container datastores) · `20261204T094956Z` destroy attempt |
| Target | `aws / serverless-container`: ECS Fargate ARM64, Service Connect, one public ALB per UI |
| Plan | First: 67 to create. Corrected: 20 to add, 5 to change, 13 to destroy |
| Gates | First: passed, 0 blocking, 27 accepted. Corrected: passed, 0 blocking, 14 accepted, 3 advisory (Conftest IP-007 flagged that the RDS instance, the ElastiCache group and the old secret would be deleted) |
| Cost estimate | First: about $145/month (ALBs $44.53, Fargate $36.04, NAT $32.85, RDS $13.98, ElastiCache $11.68). Corrected: about $133/month |
| AI verdict | Medium risk, "approve with caution", on both plans |
| Approval | Both plans were approved by me, through the delegated-approval setting I use for test runs |

## Plan excerpts

From `.infra-pilot/runs/example-voting-app/<run-id>/plan.txt`, trimmed with `…`. Account ID, KMS
key ID and secret ARN suffix redacted.

**First plan** (`20261204T090932Z`):

```hcl
  # module.alb_vote.aws_vpc_security_group_ingress_rule.listener["0.0.0.0/0"] will be created   (lines 454-471)
  + resource "aws_vpc_security_group_ingress_rule" "listener" {
      + cidr_ipv4              = "0.0.0.0/0"
      + from_port              = 80
      + ip_protocol            = "tcp"
      + to_port                = 80
    }

  # module.db.aws_db_instance.this will be created                            (lines 473-556)
  + resource "aws_db_instance" "this" {
      + allocated_storage                     = 20
      + backup_retention_period               = 7
      + deletion_protection                   = false
      + engine                                = "postgres"
      + engine_version                        = "16"
      + instance_class                        = "db.t4g.micro"
      + multi_az                              = false
      + password                              = (sensitive value)
      + publicly_accessible                   = false
      + storage_encrypted                     = true
      + username                              = "postgres"
      …
    }

  # module.redis.aws_elasticache_replication_group.this will be created       (lines 1306-1361)
  + resource "aws_elasticache_replication_group" "this" {
      + at_rest_encryption_enabled     = "true"
      + auth_token                     = (sensitive value)
      + engine                         = "redis"
      + engine_version                 = "7.1"
      + node_type                      = "cache.t4g.micro"
      + transit_encryption_enabled     = true
      …
    }
```

**Corrected plan** (`20261204T092846Z`). The part being removed from the worker's task definition
shows the problem with the first deploy: the worker got a database user name and password, but no
address for the database or Redis.

```hcl
  # module.worker.aws_ecs_task_definition.this must be replaced                (lines 1115-1166)
-/+ resource "aws_ecs_task_definition" "this" {
      ~ container_definitions    = jsonencode(
            [
              - {
                  - environment            = [
                      - { name = "POSTGRES_USER", value = "postgres" },
                    ]
                  - secrets                = [
                      - { name = "POSTGRES_PASSWORD", valueFrom = "arn:aws:secretsmanager:us-east-1:<account-id>:secret:example-voting-app/dev/db-password-<suffix>" },
                    ]
                  …
                },
            ]
        ) -> (known after apply) # forces replacement
    }

  # module.db.aws_db_instance.this will be destroyed                          (lines 89-172)
  - resource "aws_db_instance" "this" { … }

  # module.db.aws_ecs_service.this will be created                            (lines 202-266)
  + resource "aws_ecs_service" "this" {
      + launch_type                        = "FARGATE"
      + name                               = "db"
      + network_configuration { assign_public_ip = false … }
      + service_connect_configuration {
          + enabled   = true
          + service {
              + discovery_name = "db-sc"
              + client_alias { dns_name = "db", port = 5432 }
            }
        }
    }

  # module.datastore_secrets.aws_secretsmanager_secret.this["db-password"] will be created   (lines 11-33)
  + resource "aws_secretsmanager_secret" "this" {
      + kms_key_id                     = "arn:aws:kms:us-east-1:<account-id>:key/<key-id>"
      + name                           = "example-voting-app/dev/datastores/db-password"
      + recovery_window_in_days        = 0
    }

  # module.datastore_secrets.random_password.generated["db-password"] will be created        (lines 48-64)
  + resource "random_password" "generated" {
      + length      = 32
      + special     = false
      …
    }
```

## What the AI review said

**First plan:** medium risk, approve with caution. To its credit, it spotted the real problem:

| Severity | Point (quoted, shortened) |
|---|---|
| high | "The apps probably connect to the hard-coded hostnames 'db' and 'redis'. … The spec also passes no host env vars. The services will likely fail to reach their datastores." It suggested adding host variables, adding DNS aliases, "or switch both datastores to container mode." |
| medium | "RDS PostgreSQL 16 uses its default rds.force_ssl=1. Unless the worker and result clients use SSL, their connections will be rejected." |
| medium | "If the second password is a Redis AUTH token, or if in-transit encryption is enabled, the 'vote' and 'worker' Redis clients will fail." |
| low | "The spec describes one ALB serving both UIs, but the plan creates two ALBs." |

**Corrected plan:** medium risk, approve with caution.

| Severity | Point (quoted, shortened) |
|---|---|
| medium | "The existing RDS instance will be deleted … Any dev data in it will be lost, and conftest IP-007 flags this." |
| medium | "Nothing in the plan gives the Postgres container persistent storage … database data will be lost whenever the task restarts." It suggested an EFS volume. |
| medium | "Check that 'POSTGRES_PASSWORD' in the result and worker tasks and in the db container come from the same new secret." |
| low | "Several notes are out of date: they describe managed RDS PostgreSQL … while both datastores now use container mode." |

## My review

| # | Area | What I found | My call |
|---|---|---|---|
| 1 | Exposure | Two public ALBs on HTTP port 80, one per UI. The worker, Postgres and Redis have no public entry, and no task gets a public IP. The first plan's RDS wasn't public either. The register entries that allowed the HTTP listeners were written on 3 Dec for a different test. | **Accept-with-risk** for this test only (fake votes, torn down the same day). **Change** for the register: one app per entry, with an expiry. |
| 2 | IAM | Each service has its own execution and task role. The execution policy reads only its own secret, and `kms:Decrypt` only works through Secrets Manager (`modules/aws/ecs-service/main.tf`, lines 85-95). ECR pull covers every repository. Task roles have no permissions. | **Accept-with-risk** for dev. **Change** for later: limit ECR pull to this app's repositories. |
| 3 | Encryption | First plan: RDS encrypted, ElastiCache encrypted at rest and in transit. Corrected plan: the secret uses our own key, but the Postgres and Redis containers have no disk encryption or TLS inside the VPC. | **Accept-with-risk** for dev: fake data, private subnets only. |
| 4 | Secrets | The DB password is generated (32 characters), stored in Secrets Manager and passed to the tasks as a secret, not a plain variable. Nothing literal in the spec or plan, and gitleaks passed. | **Accept** |
| 5 | Cost | About $145/month first, $133 after the fix. Two ALBs cost $44.53; one ALB routing by host name would save about $22. | **Accept** for a same-day test. I'd revisit before anything long-lived. |
| 6 | Blast radius | The corrected plan deletes RDS, ElastiCache and the old secret (3 advisory findings). They only held test votes from the broken first deploy. | **Accept**: throwaway data. |
| 7 | Destroy | The agent's destroy failed at the plan step: the AWS provider stopped responding (P46). The cleanup ran anyway and deleted the state bucket while resources were still up (P45), so everything was removed by hand with the AWS CLI and every region was checked back to zero. | **Change**, done: cleanup now waits for a successful destroy and a clean sweep, and plans retry with lower parallelism. |
| 8 | Will it work | The first plan couldn't work. The apps use the bare names `db` and `redis`, and the plan gave them neither an address nor a matching DNS name. The AI's own spec note said so (`deploy.ai.yaml`, line 71). | **Change** (change 1 below) |

## AI changes I rejected or corrected

### 1. Managed RDS and ElastiCache with no address for the apps: rejected

The AI's spec (`deploy.ai.yaml`, lines 54 and 60) put both `db` and `redis` in `mode: managed`:
"a managed PostgreSQL 16 (db.t4g.micro) is used" and "a managed ElastiCache Redis 7 is assumed."
The same draft even warned, on line 71, that "those bare names won't resolve to RDS or ElastiCache
endpoints," and then went ahead anyway.

That's exactly what broke. The first deploy applied all 67 resources, but verify came back 5/6.
The worker logged "Waiting for db: Name or service not known" 121 times in two minutes
(`diagnosis.md`), because its task definition only had a user name and password, with no host.

The agent switched both datastores to containers during the fix. Service Connect publishes them
under the exact names the code already uses, and I reviewed and approved the change:

```diff
$ diff deployments/example-voting-app/deploy.ai.yaml deployments/example-voting-app/deploy.yaml
54c54,55
<       mode: managed
---
>       mode: container
>       image: postgres:16-alpine
60c61,62
<       mode: managed
---
>       mode: container
>       image: redis:7-alpine
```

It was the right call for this test. The app hard-codes `db` and `redis`, so containers fix
connectivity without touching the app. They also sidestep the RDS SSL and Redis AUTH problems the
AI review raised, and cost less for a short test. To stop this happening again, the spec prompt
now requires every service that talks to a datastore to be given its address (lesson P44).

### 2. Persistent storage for Postgres: not for dev

On the corrected plan, the AI suggested an EFS volume so Postgres data would survive a task
restart. I didn't take it. This database holds fake votes for a test that gets destroyed the same
day, and EFS would add a file system, mount targets and access points to review and clean up. If
an environment ever needs to keep data, it should use EFS or go back to managed RDS, this time with
the address wired in properly. (This one is my decision; it isn't written in any run file.)

### 3. The AI's diagnosis of the worker failure: partly right

The diagnosis (`20261204T090932Z/diagnosis.md`) ended with "fix type: unknown", and its first idea
was that the module might skip Service Connect for a service with no port. That wasn't the
problem. The two real causes were:

- the missing address (change 1, P44), and
- start-up order. A Service Connect client only learns about services that already existed when it
  started, and the worker started before `db` and `redis` (P43). The corrected run forced a fresh
  deployment of `vote`, `result` and `worker` after the apply, which you can see in that run's
  `trace.jsonl`.

The AI did mention ordering, as its third note. Once both were fixed, verify passed 8/8, including
the new check that reads the worker's logs.

## Earlier corrections on this app

These happened on 3 Dec. The exact AI text wasn't kept, so the evidence is the lesson entry and the
code or spec change that followed.

| Lesson | What happened | What I decided |
|---|---|---|
| P34 | The app's Postgres password was hard-coded in the source, so the only way to deploy it was to put a literal secret in the deployment. | Rejected. I kept the secret scanner strict and changed the app to read `POSTGRES_PASSWORD` from the environment. The spec now injects it as a secret (`deploy.yaml`, lines 34-36 and 47-49). |
| P37 | On the EKS version, the AI gave both UIs the same privileged local port (`localhost:80`) for the port-forward check. | Rejected. A guard now refuses local ports below 1024 and duplicates. |

## Outcome

| | |
|---|---|
| Applied | First plan 67/67; corrected plan 38 changes |
| Verify | First: failed, 5/6 (the worker couldn't find `db`). Corrected: 8/8 healthy, both UIs returned HTTP 200 |
| Destroyed | 4 Dec. The agent's destroy failed, so I removed everything by hand and checked every region was back to zero. That destroy bug is fixed now (P46, P47) |
| Follow-ups | Tie register exceptions to one app · limit ECR pull per app · update the stale notes in `deploy.yaml` (lines 70-76) that still describe RDS and ElastiCache · decide between one ALB with host routing and two ALBs |
