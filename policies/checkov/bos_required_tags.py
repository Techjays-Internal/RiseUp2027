"""CKV_BOS_1: every taggable resource carries Project, Environment, Owner and ManagedBy.

Why: docs/AWS-ACCESS.md requires tags on everything created ("Tag everything you create"), and the monitoring module's
budget counts only costs tagged Environment=<env>: an untagged resource is spend nobody sees. The tags come from the
provider's default_tags, which resolve only in a plan, so this check runs on plan JSON (tags_all). In a static scan it
returns UNKNOWN instead of failing every resource.
"""

from __future__ import annotations

from typing import Any

from checkov.common.models.enums import CheckCategories, CheckResult
from checkov.terraform.checks.resource.base_resource_check import BaseResourceCheck

from _util import unwrap

REQUIRED = ("Project", "Environment", "Owner", "ManagedBy")

TAGGABLE = [
    "aws_vpc", "aws_subnet", "aws_internet_gateway", "aws_route_table", "aws_security_group",
    "aws_default_security_group", "aws_instance", "aws_eip", "aws_iam_role", "aws_iam_instance_profile",
    "aws_iam_policy", "aws_kms_key", "aws_ssm_parameter", "aws_sns_topic", "aws_cloudwatch_metric_alarm",
    "aws_cloudwatch_log_group", "aws_flow_log", "aws_dlm_lifecycle_policy", "aws_budgets_budget", "aws_s3_bucket",
    "aws_ecr_repository", "aws_codebuild_project", "aws_ssm_document",
]


class RequiredTags(BaseResourceCheck):
    def __init__(self) -> None:
        super().__init__(
            name="BOS: resources carry Project, Environment, Owner and ManagedBy tags",
            id="CKV_BOS_1",
            categories=[CheckCategories.CONVENTION],
            supported_resources=TAGGABLE,
        )

    def scan_resource_conf(self, conf: dict[str, Any]) -> CheckResult:
        tags_all = unwrap(conf.get("tags_all"))
        if not isinstance(tags_all, dict):
            return CheckResult.UNKNOWN  # static scan: default_tags are not resolved here
        missing = [t for t in REQUIRED if not unwrap(tags_all.get(t))]
        return CheckResult.FAILED if missing else CheckResult.PASSED


check = RequiredTags()
