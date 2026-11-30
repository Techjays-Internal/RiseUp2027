# aws-network

A VPC with one public subnet, an internet gateway, rejected-traffic flow logs, and the
default security group emptied. No NAT gateway: BOS runs on one host that serves HTTPS
itself, so nothing needs a private subnet yet.

```hcl
module "network" {
  source = "../../../modules/aws-network"
  name              = "bos-dev"
  cidr              = "10.40.0.0/16"
  availability_zone = "us-east-1a"
}
```

Safe defaults: public IPs are not auto-assigned (the host gets an Elastic IP explicitly),
flow logs are on, the default security group has no rules.
