# aws-ssm-secrets

Parameter Store settings under one prefix, as BOS's servers read them. Generated secrets
use write-only arguments, so **no secret value is ever in Terraform state or a plan**.
Values a person supplies start as `unset` (BOS's own placeholder) and are filled with
`aws ssm put-parameter --overwrite`; Terraform never touches them again.

```hcl
module "secrets" {
  source    = "../../../modules/aws-ssm-secrets"
  prefix    = "/bos-dev"
  generated = ["POSTGRES_PASSWORD", "BRAIN_SERVER_TOKEN"]
  manual    = ["MEMORY_TOKEN"]
  plain     = { BRAIN_MODEL = "fake" }
}
```
