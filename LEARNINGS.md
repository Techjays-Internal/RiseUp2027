# Learnings

Public repositories studied, the pattern taken from each, and how it was applied to BOS. Where a note says
"to verify", I wrote it from what I already knew of the repository, not from reading it this week. Tick the box after
checking it against the linked file.

## Repositories

### 1. terraform-aws-modules/terraform-aws-ec2-instance
https://github.com/terraform-aws-modules/terraform-aws-ec2-instance

- **Pattern.** Instance hardening is set through inputs whose safe value is the default. `metadata_options` defaults
  to IMDSv2 (`http_tokens = "required"`); root and EBS block devices are typed objects; the AMI is a variable or an
  SSM parameter lookup.
- **Applied.** `modules/compute` has IMDSv2 required and hop limit 1 (stricter: containers can't reach the host
  role), an encrypted gp3 root, and an AMI from Canonical's public SSM parameter, with `ignore_changes = [ami]` so a
  new Ubuntu release never plans a replacement. The data volume is a separate module (`storage`) rather than an
  `ebs_block_device` block, so it outlives the instance.
- [ ] to verify: the module's `metadata_options` default and its EBS volume handling

### 2. terraform-aws-modules/terraform-aws-vpc
https://github.com/terraform-aws-modules/terraform-aws-vpc

- **Pattern.** NAT Gateways are opt-in (`enable_nat_gateway`), with `single_nat_gateway` as a cost lever. VPC flow
  logs, and locking down the default security group, are standard inputs.
- **Applied.** No NAT Gateway at all, saving about $33/month: one host in a public subnet behind a 80/443-only
  security group reaches SSM and package mirrors through the internet gateway. Flow logs are on, KMS-encrypted, with
  retention as an input; the default security group is closed (`modules/network`, copied from Week 1).
- [ ] to verify: `enable_nat_gateway` default and the `manage_default_security_group` behaviour

### 3. bridgecrewio/checkov
https://github.com/bridgecrewio/checkov (custom Python checks: `docs/3.Custom Policies/Python Custom Policies.md`)

- **Pattern.** A custom check is a class with `supported_resources` and `scan_resource_conf`, loaded with
  `--external-checks-dir`. The same check runs on HCL (values wrapped in lists) and on plan JSON (raw values).
  Skips are inline comments with a reason.
- **Applied.** CKV_BOS_1–4 and 6 (`policies/checkov/`), with `_util.unwrap` handling both shapes, and every skip
  inline with its reason. The lesson from Week 1 that carried over: checkov on a plan can't evaluate values that are
  "known after apply", so the plan gate skips exactly those five checks and the static gate covers them.
- [ ] to verify: the documented custom-check base class and the plan-enrichment flag

### 4. aws-actions/configure-aws-credentials
https://github.com/aws-actions/configure-aws-credentials

- **Pattern.** GitHub OIDC: the workflow asks for `id-token: write`, and the role's trust policy restricts the
  token's `sub` claim (repository, branch or environment) and its audience `sts.amazonaws.com`. No stored keys.
- **Applied.** `modules/github-oidc`: the plan role is trusted from `main` only; each apply role is trusted only from
  its GitHub environment (`repo:<r>:environment:bos-<env>`), whose required reviewer is the approval.
  `deploy.yml` uses it. The feature is off until there's a private repository (D48).
- [ ] to verify: the README's recommended trust-policy conditions

### 5. infracost/infracost (considered, not adopted)
https://github.com/infracost/infracost

- **Pattern.** It reads plan JSON and prices each resource from a pricing API, showing a cost diff in a pull request.
- **Not adopted.** It needs an API key and sends plan details to an external service, and our plans name internal
  BOS resources (D38). Taken from it: price the **plan**, not a hand-written list. `scripts/cost_estimate.py` reads the
  same plan JSON the gates read.
- [ ] to verify: what Infracost sends by default

## Lessons applied to BOS

1. **Read the application, not only its hosting docs.** BOS's deploy script hard-codes us-east-1 and `COMPOSE_FILE`,
   and it falls back to production's SSM prefix if `server.env` is missing. Each of these shaped a decision: the
   region (Week 1 D3), the sandbox overlay, and per-environment IAM. `make app-preflight-<env>` now tests the IAM
   part on the live host.
2. **A data store belongs on its own lifecycle.** Moving Postgres onto a separate volume removed the "replacing the
   host replaces the database" risk that Week 1 could only document.
3. **Cheap is a design input, not an afterthought.** No NAT Gateway, Graviton instances, office hours for dev,
   teardown for staging, a budget alarm, and the estimate printed before every approval.
4. **Every rule an agent must follow needs something that enforces it.** The never-list in the skill pack names the
   deny rule, policy or script behind each line.
5. **Test your safety checks.** Every new rule here (CKV_BOS_6, the hard-coded-credential guard) got a negative test
   the same day it was written. In Week 1, a negative test was the only thing that noticed a silently broken guard.
