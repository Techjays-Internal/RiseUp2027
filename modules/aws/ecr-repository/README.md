# ECR repository (`aws/ecr-repository`)

Private container image repository with immutable tags, scanning on push, KMS encryption and a lifecycle policy.

## Usage

```hcl
module "registry" {
  source      = "../../modules/aws/ecr-repository"
  name        = "shop/web"
  kms_key_arn = module.kms.key_arn
}
```

## Security defaults

- Immutable tags: an image tag can never be overwritten.
- Scan on push.
- KMS encryption (customer-managed key when provided).
- Lifecycle policy keeps the newest `max_image_count` images.
- `force_delete` is off by default (test environments only).

## Local emulator (Floci)

**Runs for real** (a registry container stores pushed images). Verified by `terraform test`.

## Scanner notes

Checkov and Trivy: no findings.

## Inputs

| Name | Type | Default | Description |
|---|---|---|---|
| `name` | `string` | required | Repository name, e.g. <app>/<service>. |
| `kms_key_arn` | `string` | `null` | Customer-managed KMS key for image encryption (module kms-key output key_arn). Null uses the AWS-managed ECR key. |
| `max_image_count` | `number` | `30` | Number of most recent images to keep; older images expire. |
| `force_delete` | `bool` | `false` | Allow deleting the repository while it still holds images (test environments only). |
| `tags` | `map(string)` | `{}` | Tags applied to every resource. |

## Outputs

| Name | Description |
|---|---|
| `repository_url` | Repository URL for docker push/pull. |
| `repository_name` | Repository name. |
| `repository_arn` | Repository ARN, for IAM policies. |

## Tests

`terraform test` in this directory runs against the local emulator (`AWS_ENDPOINT_URL=http://localhost:4566`), applies the module, checks its outputs and destroys everything.
