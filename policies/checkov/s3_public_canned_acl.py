"""CKV_IP_2: S3 buckets must not use a public canned ACL.

The built-in CKV_AWS_375 only inspects explicit access_control_policy grants on
aws_s3_bucket_acl, so a canned ACL such as acl = "public-read" passes it.
"""
from typing import Any, Dict, List

from checkov.common.models.enums import CheckCategories, CheckResult
from checkov.terraform.checks.resource.base_resource_check import BaseResourceCheck

PUBLIC_ACLS = {"public-read", "public-read-write", "authenticated-read"}


class S3PublicCannedACL(BaseResourceCheck):
    def __init__(self) -> None:
        super().__init__(
            name="Ensure S3 buckets do not use a public canned ACL",
            id="CKV_IP_2",
            categories=(CheckCategories.NETWORKING,),
            supported_resources=("aws_s3_bucket_acl", "aws_s3_bucket"),
        )

    def scan_resource_conf(self, conf: Dict[str, List[Any]]) -> CheckResult:
        acl = conf.get("acl")
        if isinstance(acl, list):
            acl = acl[0] if acl else None
        if acl is None:
            return CheckResult.UNKNOWN
        self.evaluated_keys = ["acl"]
        return CheckResult.FAILED if str(acl) in PUBLIC_ACLS else CheckResult.PASSED


check = S3PublicCannedACL()
