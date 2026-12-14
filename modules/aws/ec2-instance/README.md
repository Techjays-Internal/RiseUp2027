# EC2 instance (`aws/ec2-instance`)

A single EC2 instance that runs one container image at boot (Docker via user data), or a custom bootstrap script, with its own security group and instance profile.

## Usage

```hcl
module "vm" {
  source          = "../../modules/aws/ec2-instance"
  name            = "petclinic"
  ami             = "ami-amazonlinux2023"
  vpc_id          = module.network.vpc_id
  subnet_id       = module.network.subnet_ids[0]
  app_port        = 8080
  container_image = "springio/petclinic:3.4"
  kms_key_arn     = module.kms.key_arn
}
```

## Security defaults

- IMDSv2 only (`http_tokens = required`).
- Root volume encrypted with the customer-managed key.
- No public IP unless `associate_public_ip = true`.
- Security group: app port only from the VPC CIDR; egress HTTPS for image pulls.
- Instance profile with only the SSM managed-instance policy (no SSH keys needed).

## Local emulator (Floci)

**Runs for real** as a Docker container (the instance reaches `running`). Verified by `terraform test` (2 runs). Whether the emulator executes the user-data bootstrap (starting the application container) was not verified.

## Scanner notes

Trivy AWS-0104 (egress 0.0.0.0/0 on 443) is a deliberate dev tradeoff for image pulls, covered by the dev/test risk register. Production should use VPC endpoints and an egress proxy.

## Inputs

| Name | Type | Default | Description |
|---|---|---|---|
| `name` | `string` | required | Instance name. |
| `ami` | `string` | required | AMI ID. On the local emulator, aliases such as ami-amazonlinux2023 map to Docker images. |
| `instance_type` | `string` | `"t3.micro"` | Instance type. |
| `vpc_id` | `string` | required | VPC (module vpc-network output vpc_id). |
| `subnet_id` | `string` | required | Private subnet (one of module vpc-network output subnet_ids). |
| `app_port` | `number` | `null` | Port the application listens on; opened only to the VPC CIDR. Null opens nothing. |
| `container_image` | `string` | `null` | Container image to run with Docker at boot on app_port. Ignored when user_data is set. |
| `user_data` | `string` | `null` | Custom bootstrap script (overrides the container bootstrap). |
| `associate_public_ip` | `bool` | `false` | Give the instance a public IP (not recommended; put a load balancer in front instead). |
| `additional_security_group_ids` | `list(string)` | `[]` | Extra security groups, e.g. one that allows traffic from a load balancer. |
| `enable_ssm` | `bool` | `true` | Attach AmazonSSMManagedInstanceCore for Session Manager access (no SSH keys or port 22). |
| `root_volume_size` | `number` | `20` | Root volume size in GiB. |
| `configure_root_volume` | `bool` | `true` | Manage the root volume (encrypted gp3, kms_key_arn). Keep true on AWS; false only for local emulators whose AMIs have no block-device mappings (Floci). |
| `kms_key_arn` | `string` | `null` | Customer-managed KMS key for the root volume (module kms-key output key_arn). |
| `tags` | `map(string)` | `{}` | Tags applied to every resource. |

## Outputs

| Name | Description |
|---|---|
| `instance_id` | Instance ID (health check: instance state running). |
| `private_ip` | Private IP address. |
| `security_group_id` | Instance security group. |
| `role_name` | Instance role name, to attach further least-privilege policies. |

## Tests

`terraform test` in this directory runs against the local emulator (`AWS_ENDPOINT_URL=http://localhost:4566`), applies the module, checks its outputs and destroys everything.
