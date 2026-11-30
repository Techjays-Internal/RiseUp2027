"""CKV_IP_1: ECS containers must not run privileged.

Replaces the built-in CKV_AWS_334, which never fires in Checkov 3.4.11: it reads the
key "privilege" while the ECS container definition key is "privileged".
Handles both source scans (container_definitions parsed from jsonencode) and plan scans
(container_definitions as a JSON string).
"""
import json
from typing import Any, Dict, List

from checkov.common.models.enums import CheckCategories, CheckResult
from checkov.terraform.checks.resource.base_resource_check import BaseResourceCheck


def _containers(value: Any) -> List[Dict[str, Any]]:
    # Unwrap the single-element lists Checkov uses for attribute values.
    while isinstance(value, list) and len(value) == 1 and not isinstance(value[0], dict):
        value = value[0]
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            return []
    if isinstance(value, dict):
        return [value]
    if isinstance(value, list):
        return [c for c in value if isinstance(c, dict)]
    return []


class ECSPrivilegedContainer(BaseResourceCheck):
    def __init__(self) -> None:
        super().__init__(
            name="Ensure ECS containers do not run privileged",
            id="CKV_IP_1",
            categories=(CheckCategories.GENERAL_SECURITY,),
            supported_resources=("aws_ecs_task_definition",),
        )

    def scan_resource_conf(self, conf: Dict[str, List[Any]]) -> CheckResult:
        defs = conf.get("container_definitions")
        if defs is None:
            return CheckResult.UNKNOWN
        containers = _containers(defs)
        if not containers:
            return CheckResult.UNKNOWN
        self.evaluated_keys = ["container_definitions"]
        for c in containers:
            if c.get("privileged") in (True, "true", "True"):
                return CheckResult.FAILED
        return CheckResult.PASSED


check = ECSPrivilegedContainer()
