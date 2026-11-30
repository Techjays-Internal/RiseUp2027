# scheduler

Office hours for a host: EventBridge Scheduler starts it and stops it on a cron, in a timezone. Defaults are today's
dev server (`salesops-dev-start` / `salesops-dev-stop`: 09:00 to 21:00 IST, weekdays). The role may start and stop that
one instance and nothing else. That cuts a t4g host's bill by about 64%.

Note: a host started by the schedule keeps its Elastic IP, so its sslip.io hostname and certificate stay valid.

## Usage

```hcl
module "scheduler" {
  source = "../../modules/scheduler"

  name         = "bos-dev"
  instance_id  = module.host.instance_id
  instance_arn = module.host.instance_arn
}
```

Outputs: `schedule_names`, `role_arn`.
