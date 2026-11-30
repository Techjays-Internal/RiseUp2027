# monitoring

What watches the BOS host from outside it, as today (`docs/AWS-ACCESS.md`, "The host itself" and the dev budget in
`docs/DEV-SERVER.md`):

- an SNS topic, encrypted with the environment key, with email subscriptions;
- `StatusCheckFailed_Instance` and `StatusCheckFailed_System` alarms (the second can auto-recover the instance);
- a CPU-credit alarm for burstable hosts;
- a monthly budget that notifies the topic at 80% actual and 100% forecast.

Everything inside the host (mail not read, Brain events stuck, disk over 85%, certificate under 21 days, hourly
preflight) stays with `deploy/aws/salesops-v15-alerts.py`, which the BOS deploy installs. Week 3's triage agent reads
both.

Gotchas:
- Each email subscription must be confirmed once from the inbox, or nothing arrives.
- With `budget_filter_by_tag = true` (default), activate the `Environment` cost allocation tag in Billing first,
  or the budget sees $0 and never fires.

## Usage

```hcl
module "monitoring" {
  source = "../../modules/monitoring"

  name               = "bos-dev"
  environment        = "dev"
  instance_id        = module.host.instance_id
  kms_key_arn        = module.kms.key_arn
  alarm_emails       = var.alarm_emails
  monthly_budget_usd = 25
}
```

Outputs: `alerts_topic_arn`, `alarm_names`, `budget_name`.
