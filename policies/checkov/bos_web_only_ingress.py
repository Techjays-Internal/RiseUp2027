"""CKV_BOS_2: a BOS host is reached on 80 and 443 only, and never on SSH or a service port.

Why: docker-compose.server.yml publishes only Caddy (80, 443); every BOS server is reached through SSM Session Manager,
with no port 22 (docs/AWS-ACCESS.md, docs/DEV-SERVER.md). Postgres, Memory, the Brain and SalesOps (5432, 5540-5544,
8000, 8090) must never be reachable from outside the host. Checkov's built-ins catch 22 and 3389 from 0.0.0.0/0, not our
service ports, and they allow 22 from a "trusted" range, which BOS does not.
"""

from __future__ import annotations

from typing import Any

from checkov.common.models.enums import CheckCategories, CheckResult
from checkov.terraform.checks.resource.base_resource_check import BaseResourceCheck

from _util import as_int, as_list, unwrap

WEB_PORTS = {80, 443}
INTERNET = {"0.0.0.0/0", "::/0"}
NEVER = {22, 3389, 5432, 5540, 5541, 5542, 5543, 5544, 8000, 8080, 8090, 2375}


def _bad(from_port: int | None, to_port: int | None, protocol: Any, cidrs: list[str]) -> bool:
    protocol = str(unwrap(protocol))
    if protocol in ("-1", "all"):
        from_port, to_port = 0, 65535
    if from_port is None or to_port is None:
        return False  # unknown at plan time: built-in checks and review cover it
    ports = set(range(from_port, to_port + 1)) if to_port - from_port < 70000 else set()
    if ports & NEVER:
        return True
    return bool(set(cidrs) & INTERNET) and not ports <= WEB_PORTS


class WebOnlyIngress(BaseResourceCheck):
    def __init__(self) -> None:
        super().__init__(
            name="BOS: ingress is 80/443 only; never SSH or a BOS service port",
            id="CKV_BOS_2",
            categories=[CheckCategories.NETWORKING],
            supported_resources=["aws_vpc_security_group_ingress_rule", "aws_security_group", "aws_security_group_rule"],
        )

    def scan_resource_conf(self, conf: dict[str, Any]) -> CheckResult:
        rules: list[tuple[Any, Any, Any, list[str]]] = []
        if self.entity_type == "aws_vpc_security_group_ingress_rule":
            cidrs = [c for c in (unwrap(conf.get("cidr_ipv4")), unwrap(conf.get("cidr_ipv6"))) if c]
            rules.append((conf.get("from_port"), conf.get("to_port"), conf.get("ip_protocol"), cidrs))
        elif self.entity_type == "aws_security_group_rule":
            if unwrap(conf.get("type")) != "ingress":
                return CheckResult.PASSED
            cidrs = as_list(conf.get("cidr_blocks")) + as_list(conf.get("ipv6_cidr_blocks"))
            rules.append((conf.get("from_port"), conf.get("to_port"), conf.get("protocol"), cidrs))
        else:
            for ingress in as_list(conf.get("ingress")):
                if isinstance(ingress, dict):
                    cidrs = as_list(ingress.get("cidr_blocks")) + as_list(ingress.get("ipv6_cidr_blocks"))
                    rules.append((ingress.get("from_port"), ingress.get("to_port"), ingress.get("protocol"), cidrs))
        for from_port, to_port, protocol, cidrs in rules:
            if _bad(as_int(from_port), as_int(to_port), protocol, [str(c) for c in cidrs]):
                return CheckResult.FAILED
        return CheckResult.PASSED


check = WebOnlyIngress()
