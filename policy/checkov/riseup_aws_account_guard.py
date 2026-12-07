"""RISEUP_AWS_1: every AWS provider pins allowed_account_ids.

Why: on 2 Dec 2026 the default AWS profile on the lead's laptop turned out to be a client's
account. A provider without allowed_account_ids plans and applies against whatever account
the shell happens to be signed in to. With it, Terraform refuses before touching anything.
"""

from checkov.common.models.enums import CheckCategories, CheckResult
from checkov.terraform.checks.provider.base_check import BaseProviderCheck


class AwsProviderPinsAccount(BaseProviderCheck):
    def __init__(self) -> None:
        super().__init__(
            name="AWS provider must pin allowed_account_ids to the sandbox account",
            id="RISEUP_AWS_1",
            categories=[CheckCategories.GENERAL_SECURITY],
            supported_provider=["aws"],
        )

    def scan_provider_conf(self, conf: dict) -> CheckResult:
        allowed = conf.get("allowed_account_ids")
        if not allowed or allowed == [[]] or allowed == [None]:
            return CheckResult.FAILED
        return CheckResult.PASSED


check = AwsProviderPinsAccount()
