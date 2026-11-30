"""CKV_BOS_4: every BOS host is snapshotted.

Why: the host's root disk holds the Postgres volume; today's prod disk is snapshotted daily and every 4 hours, and a
restore was tested (docs/AWS-ACCESS.md, "Snapshots"). Our DLM policy (modules/backup) snapshots volumes by their
Snapshot tag, so an instance whose root volume lacks the tag silently has no backups. Nothing built in checks this.
"""

from __future__ import annotations

from typing import Any

from checkov.common.models.enums import CheckCategories, CheckResult
from checkov.terraform.checks.resource.base_resource_check import BaseResourceCheck

from _util import as_list, unwrap


class HostSnapshotted(BaseResourceCheck):
    def __init__(self) -> None:
        super().__init__(
            name="BOS: the host's root volume carries the Snapshot tag the DLM policy targets",
            id="CKV_BOS_4",
            categories=[CheckCategories.BACKUP_AND_RECOVERY],
            supported_resources=["aws_instance"],
        )

    def scan_resource_conf(self, conf: dict[str, Any]) -> CheckResult:
        for device in as_list(conf.get("root_block_device")):
            if not isinstance(device, dict):
                continue
            tags = unwrap(device.get("tags")) or {}
            if isinstance(tags, dict) and unwrap(tags.get("Snapshot")):
                return CheckResult.PASSED
        return CheckResult.FAILED


check = HostSnapshotted()
