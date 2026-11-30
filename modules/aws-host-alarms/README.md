# aws-host-alarms

An encrypted SNS topic and three alarms on the host: status check (BOS prod has this today),
root disk over 85% and memory over 90% (from the CloudWatch agent aws-compose-host installs).
The disk threshold matches `salesops-v15-alerts`, so both agree on when the disk is full.

```hcl
module "alarms" {
  source       = "../../../modules/aws-host-alarms"
  name         = "bos-staging"
  instance_id  = module.host.instance_id
  alert_emails = var.alert_emails
}
```
