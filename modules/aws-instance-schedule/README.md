# aws-instance-schedule

Starts and stops one host on weekdays (09:00 and 21:00 IST by default), as BOS dev runs
today (`salesops-dev-start`, `salesops-dev-stop`). Its role can start and stop that host only.

```hcl
module "schedule" {
  source       = "../../../modules/aws-instance-schedule"
  name         = "bos-dev"
  instance_id  = module.host.instance_id
  instance_arn = module.host.instance_arn
}
```
