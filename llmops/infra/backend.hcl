# Prepared S3 backend settings for this root (not active: see README "State").
# Same pattern as deployments/*/terraform/backend.hcl. The bucket is passed at init time:
#   -backend-config=bucket=infra-pilot-state-<account-id>-<region code>
key          = "llmops-infra/week2/terraform.tfstate"
region       = "us-east-1"
use_lockfile = true
encrypt      = true
max_retries  = 25
