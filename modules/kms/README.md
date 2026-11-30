# kms

One customer-managed KMS key per BOS environment, with rotation on. It encrypts the environment's SSM SecureStrings,
its flow log group and its alarm topic. The key policy lets the account administer the key through IAM, and lets
CloudWatch Logs, CloudWatch alarms, SNS and Budgets use it only for calls made on behalf of this account
(`aws:SourceAccount`).

Why per environment: the dev host's role can decrypt only the dev key, so a wrong parameter path still cannot expose
staging's secrets. Today's servers get the same split from separate SSM prefixes (`/salesops-dev/` vs `/salesops-v15/`);
the key adds a second wall.

## Usage

```hcl
module "kms" {
  source = "../../modules/kms"

  name                    = "bos-dev"
  account_id              = var.aws_account_id
  deletion_window_in_days = 7 # sandbox; keep the default 30 in production
}
```

| Input | Default | Notes |
|---|---|---|
| `name` | required | Alias, without `alias/` |
| `account_id` | required | Passed in from the root, never hard-coded |
| `deletion_window_in_days` | `30` | Safe default; sandboxes set 7 |

Outputs: `key_arn`, `key_id`, `alias_name`.
