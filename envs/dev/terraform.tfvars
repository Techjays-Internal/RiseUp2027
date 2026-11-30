# Non-secret, non-personal settings for dev. Account ID, alarm emails and bootstrap ARNs come from .env as TF_VAR_*.
region             = "us-east-1" # env-from-ssm.py hard-codes us-east-1
availability_zone  = "us-east-1a"
owner              = "riseup-devops-bootcamp"
monthly_budget_usd = 40 # t4g.medium (D66)
