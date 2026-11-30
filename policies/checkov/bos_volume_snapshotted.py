"""CKV_BOS_6: every BOS EBS volume is snapshotted.

Why: in this project the Postgres data lives on a separate data volume (modules/storage), not the root disk. The DLM
policy (modules/backup) snapshots volumes by their Snapshot tag, so a volume created without the tag, for example one
an agent adds "for more space", silently has no backups. CKV_BOS_4 covers the instance's root disk; this covers every
other volume.
"""

from __future__ import annotations

from typing import Any

from checkov.common.models.enums import CheckCategories, CheckResult
from checkov.terraform.checks.resource.base_resource_check import BaseResourceCheck

from _util import unwrap


class VolumeSnapshotted(BaseResourceCheck):
    def __init__(self) -> None:
        super().__init__(
            name="BOS: every EBS volume carries the Snapshot tag the DLM policy targets",
            id="CKV_BOS_6",
            categories=[CheckCategories.BACKUP_AND_RECOVERY],
            supported_resources=["aws_ebs_volume"],
        )

    def scan_resource_conf(self, conf: dict[str, Any]) -> CheckResult:
        for key in ("tags_all", "tags"):  # plan JSON has tags_all (default_tags merged); HCL has tags
            tags = unwrap(conf.get(key)) or {}
            if isinstance(tags, dict) and unwrap(tags.get("Snapshot")):
                return CheckResult.PASSED
        return CheckResult.FAILED


check = VolumeSnapshotted()
