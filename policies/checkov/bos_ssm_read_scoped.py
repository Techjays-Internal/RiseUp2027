"""CKV_BOS_3: a role reads only its own environment's SSM prefix.

Why: on today's servers "the server's role (salesops-dev-host-role) can read only /salesops-dev/, never /salesops-v15/"
(docs/DEV-SERVER.md). A policy that grants ssm:GetParameter* on "*" or on every parameter lets a dev host read
production's database passwords and tokens. Checkov's built-ins flag "*" resources broadly; this rule says exactly what
BOS needs and also catches parameter/* and the real servers' prefixes.
"""

from __future__ import annotations

import re
from typing import Any

from checkov.common.models.enums import CheckCategories, CheckResult
from checkov.terraform.checks.data.base_check import BaseDataCheck
from checkov.terraform.checks.resource.base_resource_check import BaseResourceCheck

from _util import as_list, policy_statements, unwrap

READ = re.compile(r"^ssm:(\*|Get\*|GetParameter\*?|GetParameters(ByPath)?)$", re.IGNORECASE)
TOO_WIDE = re.compile(r"(^\*$|:parameter/?\*$|:\*:parameter|parameter/salesops-(v15|dev))")


def _statement_bad(effect: Any, actions: list[Any], resources: list[Any]) -> bool:
    if str(unwrap(effect) or "Allow") != "Allow":
        return False
    if not any(READ.match(str(a)) or str(a) == "*" for a in actions):
        return False
    return any(TOO_WIDE.search(str(r)) for r in resources)


class SsmReadScopedPolicy(BaseResourceCheck):
    def __init__(self) -> None:
        super().__init__(
            name="BOS: SSM parameter reads are scoped to one environment's prefix",
            id="CKV_BOS_3",
            categories=[CheckCategories.IAM],
            supported_resources=["aws_iam_role_policy", "aws_iam_policy", "aws_iam_user_policy", "aws_iam_group_policy"],
        )

    def scan_resource_conf(self, conf: dict[str, Any]) -> CheckResult:
        statements = policy_statements(conf.get("policy"))
        if statements is None:
            return CheckResult.UNKNOWN  # built from a data source or unknown at plan: the data check covers it
        for s in statements:
            if not isinstance(s, dict):
                continue
            if _statement_bad(s.get("Effect"), as_list(s.get("Action")), as_list(s.get("Resource"))):
                return CheckResult.FAILED
        return CheckResult.PASSED


class SsmReadScopedDocument(BaseDataCheck):
    def __init__(self) -> None:
        super().__init__(
            name="BOS: SSM parameter reads are scoped to one environment's prefix (policy documents)",
            id="CKV_BOS_3",
            categories=[CheckCategories.IAM],
            supported_data=["aws_iam_policy_document"],
        )

    def scan_data_conf(self, conf: dict[str, Any]) -> CheckResult:
        for s in as_list(conf.get("statement")):
            if not isinstance(s, dict):
                continue
            if _statement_bad(s.get("effect"), as_list(s.get("actions")), as_list(s.get("resources"))):
                return CheckResult.FAILED
        return CheckResult.PASSED


check = SsmReadScopedPolicy()
data_check = SsmReadScopedDocument()
