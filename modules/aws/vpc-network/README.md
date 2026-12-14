# VPC network (`aws/vpc-network`)

VPC with private subnets in two or more availability zones, VPC flow logs (KMS-encryptable), a locked default security group, a workload security group (ingress from inside the VPC only) and a Cloud Map private DNS namespace (`<service>.<name>.local`). Optional public subnets with an internet gateway and NAT, and free gateway endpoints for S3/DynamoDB.

## Usage

```hcl
module "network" {
  source         = "../../modules/aws/vpc-network"
  name           = "shop"
  public_subnets = true            # real AWS with an internet-facing ALB
  kms_key_arn    = module.kms.key_arn
  tags           = local.tags
}
```

## Availability zones and region

No region or zone is hard-coded. With `azs = null` (default) the module reads
`data "aws_availability_zones"` (state `available`) for the provider's region, sorts the names and uses
the first `az_count` (default 2). Existing roots that never passed `azs` keep the same resource
addresses; in us-east-1 the zones are still `us-east-1a` and `us-east-1b`. Pass `azs` to pin zones
explicitly (for example when a zone lacks an instance type). Gateway endpoint service names use
`data "aws_region"`. The `region` output exposes that region to the root module, for ARNs such as
Bedrock foundation models, so roots need no hard-coded region either.

## NAT gateways

With `public_subnets = true` the default is one shared NAT gateway (cheapest; egress depends on one
zone). `nat_gateway_per_az = true` creates one NAT gateway, Elastic IP and private route table per
zone, and each private subnet routes through the NAT in its own zone (production shape). Index 0 keeps
its address, so switching an existing network on only adds resources.

## Security defaults

- Default security group locked (no rules).
- Workload security group: TCP ingress only from the VPC CIDR; egress to the VPC and HTTPS to the internet.
- Flow logs for all traffic, retained `log_retention_days` (365 by default), optionally KMS-encrypted.
- Subnets never assign public IPs on launch, public subnets included (only load balancers and NAT live there).

## Inputs

| Name | Type | Default | Description |
|---|---|---|---|
| `name` | `string` | required | Name prefix for all resources (usually the application name). |
| `cidr` | `string` | `"10.40.0.0/16"` | VPC CIDR block. |
| `azs` | `list(string)` | `null` | Availability zones for the subnets. Null (default) uses the first az_count available zones of the provider's region. |
| `log_retention_days` | `number` | `365` | Retention for VPC flow logs. |
| `kms_key_arn` | `string` | `null` | Optional KMS key for log encryption. |
| `tags` | `map(string)` | `{}` | Tags applied to every resource. |
| `public_subnets` | `bool` | `false` | Create public subnets (for internet-facing load balancers), an internet gateway and one NAT gateway for private workloads. Required on real AWS; not needed on the emulator. |
| `gateway_endpoints` | `list(string)` | `[]` | Gateway VPC endpoints to create ("dynamodb", "s3"): free private access for workloads without a NAT gateway, e.g. Lambda in a VPC. |
| `az_count` | `number` | `2` | Number of availability zones to use when azs is null (zones are taken from the provider's region). |
| `nat_gateway_per_az` | `bool` | `false` | With public_subnets = true: one NAT gateway per availability zone (production, zone-redundant egress) instead of a single shared NAT gateway (default, cheaper). |

## Outputs

| Name | Description |
|---|---|
| `vpc_id` |  |
| `subnet_ids` |  |
| `security_group_id` |  |
| `namespace_id` |  |
| `namespace_name` | DNS suffix for service discovery: <service>.<namespace_name> |
| `public_subnet_ids` | Public subnets for internet-facing load balancers (empty unless public_subnets = true). |
| `namespace_arn` | Cloud Map namespace ARN, for ECS Service Connect (ecs-service service_connect_namespace). |
| `cidr` | VPC CIDR block. |
| `region` | Region of the network, taken from the provider (for ARNs and region settings in the root module, instead of a hard-coded region). |

## Tests

`tests/vpc-network.tftest.hcl` plans the module offline with a mock provider. It checks that the region and zones come from the provider, the workload security group admits traffic only from the VPC, and the S3 gateway endpoint works next to a NAT gateway. Applies are covered by `../_examples/complete` (`terraform test` against the Floci emulator, which implements
`DescribeAvailabilityZones` and returns us-east-1a/b/c).
