# aws-budget

A monthly cost budget per environment, filtered by its `env` tag, alerting at 50, 90 and
100% of actual spend and 120% of forecast. BOS dev today has a $25 budget.

```hcl
module "budget" {
  source      = "../../../modules/aws-budget"
  name        = "bos-dev"
  monthly_usd = 25
  tag_value   = "dev"
  emails      = var.alert_emails
}
```
