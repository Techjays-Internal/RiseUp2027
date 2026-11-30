**Estimated cost: $23.31/month always on, $14.07/month with office hours**

us-east-1 on-demand list prices of 3 Dec 2026; an estimate, not a bill.

| Item | Resource | Always on | Office hours |
|---|---|---:|---:|
| Public IPv4 (Elastic IP) | `module.compute.aws_eip.this` | $3.65 | $3.65 |
| EC2 t4g.small | `module.compute.aws_instance.host` | $12.26 | $4.37 |
| Root gp3 20 GB | `module.compute.aws_instance.host` | $1.60 | $1.60 |
| Detailed monitoring | `module.compute.aws_instance.host` | $2.10 | $0.75 |
| KMS key | `module.kms.aws_kms_key.this` | $1.00 | $1.00 |
| AWS Budget | `module.monitoring.aws_budgets_budget.monthly[0]` | $0.00 | $0.00 |
| CloudWatch alarm | `module.monitoring.aws_cloudwatch_metric_alarm.cpu_credits[0]` | $0.10 | $0.10 |
| CloudWatch alarm | `module.monitoring.aws_cloudwatch_metric_alarm.instance_check` | $0.10 | $0.10 |
| CloudWatch alarm | `module.monitoring.aws_cloudwatch_metric_alarm.system_check` | $0.10 | $0.10 |
| Data gp3 30 GB | `module.storage.aws_ebs_volume.data` | $2.40 | $2.40 |
| **Total** | | **$23.31** | **$14.07** |

- Snapshots: $0.05/GB-month of changed blocks; a demo-sized host is typically under $1/month
- VPC flow logs: $0.50/GB ingested; one idle host is typically well under $1/month
