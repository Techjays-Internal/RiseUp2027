# network

One VPC per BOS environment: public subnets, an internet gateway, a closed default security group and VPC flow logs.
No NAT gateway, because BOS has nothing in a private subnet: Postgres is a Docker volume on the host, not a network
endpoint (see `docker-compose.server.yml`: only Caddy publishes ports).

AZs are passed in rather than looked up, so a plan needs no AWS call (this is what lets `scripts/offline-plan.sh`
run with no cloud account).

## Usage

```hcl
module "network" {
  source = "../../modules/network"

  name               = "bos-dev"
  cidr_block         = "10.40.0.0/16"
  availability_zones = ["us-east-1a"]
  kms_key_arn        = module.kms.key_arn
}
```

| Input | Default | Notes |
|---|---|---|
| `name` | required | Prefix for every resource |
| `cidr_block` | `10.40.0.0/16` | Give each environment its own range |
| `availability_zones` | required | 1 to 3 |
| `enable_flow_logs` | `true` | Safe default: on |
| `flow_log_retention_days` | `30` | |
| `kms_key_arn` | `null` | Encrypts the flow log group |
| `permissions_boundary_arn` | `null` | Applied to the flow log role |

Outputs: `vpc_id`, `vpc_cidr_block`, `public_subnet_ids`, `flow_log_group_name`.
