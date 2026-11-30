**Estimated cost: $36.38/month always on**

us-east-1 on-demand list prices of 3 Dec 2026; an estimate, not a bill.

| Item | Resource | Always on | 
|---|---|---:|
| Public IPv4 (Elastic IP) | `module.compute.aws_eip.this` | $3.65 | 
| EC2 t4g.medium | `module.compute.aws_instance.host` | $24.53 | 
| Root gp3 20 GB | `module.compute.aws_instance.host` | $1.60 | 
| Detailed monitoring | `module.compute.aws_instance.host` | $2.10 | 
| KMS key | `module.kms.aws_kms_key.this` | $1.00 | 
| AWS Budget | `module.monitoring.aws_budgets_budget.monthly[0]` | $0.00 | 
| CloudWatch alarm | `module.monitoring.aws_cloudwatch_metric_alarm.cpu_credits[0]` | $0.10 | 
| CloudWatch alarm | `module.monitoring.aws_cloudwatch_metric_alarm.instance_check` | $0.10 | 
| CloudWatch alarm | `module.monitoring.aws_cloudwatch_metric_alarm.system_check` | $0.10 | 
| Data gp3 40 GB | `module.storage.aws_ebs_volume.data` | $3.20 | 
| **Total** | | **$36.38** | 

- CodeBuild arm1.small: $0.0034/build-minute, only when a new release is built; one BOS build (~15-25 min) is typically under $0.10
- ECR: $0.10/GB-month of images kept (newest 5 per image, shared layers); BOS's four images are typically under $1/month
- Snapshots: $0.05/GB-month of changed blocks; a demo-sized host is typically under $1/month
- VPC flow logs: $0.50/GB ingested; one idle host is typically well under $1/month
