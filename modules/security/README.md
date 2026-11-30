# security

The BOS host's security group: 80 and 443 (tcp, plus 443/udp for HTTP/3) from `ingress_cidrs`, all egress. There is
no port 22 and no way to open one here; shell access is SSM Session Manager.

```hcl
module "security" {
  source        = "../../modules/security"
  name          = "bos-dev"
  vpc_id        = module.network.vpc_id
  ingress_cidrs = ["0.0.0.0/0"] # Caddy needs 80 for its certificate
}
```

| Input | Default | Notes |
|---|---|---|
| `name` | required | `<name>-host` |
| `vpc_id` | required | |
| `ingress_cidrs` | `["0.0.0.0/0"]` | validated as IPv4 CIDRs |
| `enable_http3` | `true` | 443/udp |

Outputs: `security_group_id`, `open_tcp_ports`.

Policy: CKV_BOS_2 fails any ingress rule on another port, so adding SSH here fails the gate (see `policies/tests/bad`).
