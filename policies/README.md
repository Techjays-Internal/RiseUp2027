# Policies

Every change goes through two checkov gates. Both start from checkov's built-in AWS checks and add ours:

- **Static**, on the code: `checkov -d modules -d envs -d bootstrap`, run in `make validate` and CI.
- **Plan**, on what Terraform will do: `checkov -f plan.json`, run in `make plan-<env>`, `make deploy-<env>` and the
  offline plans.

`guard.py` runs alongside both. The tool is checkov only; conftest/OPA was considered and not added (DECISIONS.md D33).

| ID | Rule | Why | Where |
|---|---|---|---|
| CKV_BOS_1 | Every taggable resource has Project, Environment, Owner, ManagedBy (plan only; tags come from `default_tags`) | Cost attribution; the budget counts only `Environment`-tagged spend | `checkov/bos_required_tags.py` |
| CKV_BOS_2 | Ingress is 80/443 only, never 22, 3389, 5432, 5540-5544, 8000, 8080, 8090, 2375 | Only Caddy is published; hosts are SSM-only | `checkov/bos_web_only_ingress.py` |
| CKV_BOS_3 | `ssm:GetParameter*` never on `*`, `parameter/*` or the real servers' prefixes | Least privilege: a host reads only its own prefix | `checkov/bos_ssm_read_scoped.py` |
| CKV_BOS_4 | Every `aws_instance` root volume carries the `Snapshot` tag the DLM policy targets | Backups by tag fail silently without it | `checkov/bos_host_snapshotted.py` |
| CKV_BOS_5 | No BOS production identifier, no hard-coded access key, secret, password or 12-digit account ID in any project file or plan | BOOTCAMP.md; "no hardcoded credentials or account IDs" | `guard.py` |
| CKV_BOS_6 | Every `aws_ebs_volume` carries the `Snapshot` tag | Postgres lives on the data volume now (`modules/storage`) | `checkov/bos_volume_snapshotted.py` |

How the required security policies map to checks:

| Policy | Checks |
|---|---|
| No unrestricted SSH | CKV_BOS_2, plus built-in CKV_AWS_24/CKV_AWS_260 |
| No publicly accessible data stores | built-in CKV_AWS_17 (RDS), CKV_AWS_53/54/55/56 (S3 public access block), CKV_BOS_2 (no Postgres port) |
| Encryption for persistent storage | built-in CKV_AWS_3/CKV_AWS_8/CKV_AWS_189 (EBS), CKV_AWS_16 (RDS), CKV_AWS_145 (S3 KMS) |
| Required resource tags | CKV_BOS_1 |
| Least-privilege IAM | CKV_BOS_3, built-in CKV_AWS_355/CKV_AWS_290/CKV_AWS_288 (no `*` actions or resources) |
| No hard-coded credentials or account IDs | CKV_BOS_5 (`guard.py`), built-in CKV_AWS_41 (provider keys) |

Every skip is inline (`#checkov:skip=ID:reason`) next to its resource, so the reason travels with the code. The
exception is the five plan-gate skips in `checkov-plan.yaml`: those checks read a KMS key ARN that is "known after
apply", so a plan can't decide them, and the static gate covers them instead.

## Negative tests: proof that the gates fail insecure changes

```bash
make policy-check        # bash policies/tests/run.sh
```

- **`tests/bad/main.tf`** contains the changes an agent proposes when asked to "make it easier":
  - SSH from anywhere
  - Postgres exposed
  - `ssm:GetParameter*` on `*`
  - a hand-written instance with no snapshot tag
  - an extra unencrypted, untagged volume
  - a public, unencrypted RDS instance
  - an S3 bucket with its public access block switched off
- **`tests/bad/reuses-production.tf.txt`** reuses the BOS production profile, prefix and instance.
- **`tests/bad/hardcoded-credentials.tf.txt`** contains an access key, a secret key and an account ID. These are AWS's
  documented example values, not real keys.

The self-test passes only if each expected rule fires on the resource it should. Output: `evidence/policy/`.
