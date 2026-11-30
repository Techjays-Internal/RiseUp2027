# Architecture

## One environment (dev shown; staging is the same with different values)

```mermaid
flowchart LR
  subgraph laptop["Your laptop"]
    make["make deploy-dev"] --> pf["preflight.sh<br/>profile · account · region"]
    pf --> plan["terraform plan -out"]
    plan --> gates["guard.py + checkov<br/>(plan gate)"]
    gates --> review["plan_summary + cost_estimate"]
    review --> approve{{"you type<br/>dev &lt;hash8&gt;"}}
    approve --> apply["terraform apply &lt;plan file&gt;"]
    apply --> ev["evidence/deployments/<br/>(sanitised)"]
  end

  subgraph aws["Sandbox account · us-east-1"]
    state[("S3 state bucket<br/>versioned · KMS · lock file<br/>prevent_destroy")]
    subgraph vpc["VPC 10.40.0.0/16"]
      subgraph pub["public subnet (us-east-1a)"]
        ec2["EC2 t4g.small<br/>Ubuntu 24.04 · Docker Compose<br/>IMDSv2 hop 1 · no SSH"]
        data[("data volume gp3 · KMS<br/>/var/lib/docker (Postgres)")]
      end
      sg["security group<br/>80/443 in · all out"]
    end
    igw["internet gateway<br/>(no NAT)"]
    eip["Elastic IP<br/>x-x-x-x.sslip.io"]
    ssm["SSM Parameter Store<br/>/bos-dev/* (write-only secrets)"]
    kms["KMS key bos-dev"]
    doc["SSM document bos-dev-app<br/>preflight / deploy"]
    dlm["DLM snapshots (Snapshot tag)"]
    cw["CloudWatch alarms → SNS → email<br/>AWS Budget $25"]
    sch["EventBridge Scheduler<br/>office hours"]
  end

  apply --> state
  apply --> vpc
  ec2 --- data
  ec2 --- sg
  ec2 --- eip
  pub --- igw
  ec2 -- "role: read /bos-dev/* only" --> ssm
  ssm --- kms
  data --- dlm
  ec2 --- cw
  sch -- "start/stop" --> ec2
  doc -- "Run Command (make app-preflight-dev)" --> ec2
```

## Data flow of a secret

1. `modules/secrets` generates a password with an ephemeral `random_password` and writes it through `value_wo`, a
   write-only attribute. The value never reaches the plan or the state; the plan shows `(write-only attribute)`.
2. The host role can call `ssm:GetParametersByPath` on `/bos-<env>` and `/bos-<env>/*` only, and `kms:Decrypt` only
   via SSM.
3. At deploy time, BOS's `env-from-ssm.py` reads `BOS_SSM_PREFIX` from `server.env` and writes the env file on the
   host.
4. `make app-preflight-<env>` checks that the host can read its own prefix and **cannot** read the other
   environment's.

## Why no NAT Gateway

There's one host, and it has to be reachable on 80/443 anyway, because Caddy serves Mission Control and needs port 80
for its certificate. So it already needs a public address. A private subnet with a NAT Gateway would add about
$33/month and an extra component, while the host would still need a public entry point through a load balancer
(about $16/month more). The security group allows only 80 and 443 in. Shell access is SSM Session Manager, which
connects outbound over 443.

## Teardown order

`make destroy-dev` uses a destroy plan, so Terraform orders it:
1. alarms, schedules and the SSM document
2. the volume attachment (the instance is stopped first)
3. the instance, the data volume (staging takes a final snapshot) and the Elastic IP
4. the security group, subnets and VPC
5. the KMS key, which is scheduled for deletion and gone after 7 days

The state bucket is in `bootstrap/`, not the environment, and has `prevent_destroy`.
