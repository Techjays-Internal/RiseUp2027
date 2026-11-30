#!/usr/bin/env python3
"""Estimate the monthly cost of what a Terraform plan will create, before anyone approves it.

    python scripts/cost_estimate.py plan.json [--markdown]

Reads the planned resources (not a hand-written list), prices the ones that cost money at us-east-1 on-demand list
prices, and prints two totals: always on, and with the office-hours scheduler when the plan has one. Usage-based items
(flow logs, snapshots, data transfer) are listed with a typical figure for one idle host, not added precisely.

This is an estimate for a go/no-go decision, not a bill. Prices were copied from the AWS price pages on 3 Dec 2026;
check the AWS Pricing Calculator before relying on them. Standard library only.
"""

from __future__ import annotations

import json
import sys
from typing import Any

HOURS = 730  # AWS's monthly hour convention
OFFICE_HOURS = 12 * 5 * 52 / 12  # scheduler module: 09:00-21:00 Mon-Fri = 260 h/month

PRICE_DATE = "3 Dec 2026"
EC2_HOURLY = {  # Linux on-demand, us-east-1
    "t4g.nano": 0.0042, "t4g.micro": 0.0084, "t4g.small": 0.0168, "t4g.medium": 0.0336,
    "t4g.large": 0.0672, "t4g.xlarge": 0.1344, "t3.micro": 0.0104, "t3.small": 0.0208,
    "t3.medium": 0.0416, "t3.large": 0.0832,
}
GP3_GB = 0.08            # per GB-month
GP3_IOPS = 0.005         # per provisioned IOPS-month above 3000
GP3_MBPS = 0.04          # per MB/s-month above 125
PUBLIC_IPV4_HOUR = 0.005  # every public IPv4, attached or not
KMS_KEY = 1.00           # per customer managed key-month
ALARM = 0.10             # per standard-resolution alarm-month
DETAILED_MONITORING = 2.10  # 7 EC2 metrics x $0.30
BUDGET = 0.0             # the first two budgets in an account are free; then $0.02/day each


def planned(plan: dict[str, Any]) -> list[tuple[str, str, dict[str, Any]]]:
    out = []
    for rc in plan.get("resource_changes", []):
        actions = rc["change"]["actions"]
        if "create" in actions or actions == ["update"] or actions == ["no-op"]:
            out.append((rc["type"], rc["address"], rc["change"].get("after") or {}))
    return out


def estimate(plan: dict[str, Any]) -> tuple[list[tuple[str, str, float, float]], list[str], bool]:
    """Rows of (item, detail, always-on $, office-hours $), usage notes, has_scheduler."""
    rows: list[tuple[str, str, float, float]] = []
    notes: list[str] = []
    resources = planned(plan)
    has_scheduler = any(t == "aws_scheduler_schedule" for t, _, _ in resources)
    run_fraction = OFFICE_HOURS / HOURS if has_scheduler else 1.0

    for rtype, addr, after in resources:
        if rtype == "aws_instance":
            itype = after.get("instance_type", "?")
            hourly = EC2_HOURLY.get(itype)
            if hourly is None:
                notes.append(f"{addr}: no price for {itype}; add it to EC2_HOURLY")
                continue
            rows.append((f"EC2 {itype}", addr, hourly * HOURS, hourly * HOURS * run_fraction))
            for dev in after.get("root_block_device") or []:
                size = dev.get("volume_size") or 8
                rows.append((f"Root gp3 {size} GB", addr, size * GP3_GB, size * GP3_GB))
            if after.get("monitoring"):
                rows.append(("Detailed monitoring", addr, DETAILED_MONITORING, DETAILED_MONITORING * run_fraction))
        elif rtype == "aws_ebs_volume":
            size = after.get("size") or 0
            extra = max(0, (after.get("iops") or 3000) - 3000) * GP3_IOPS + max(0, (after.get("throughput") or 125) - 125) * GP3_MBPS
            cost = size * GP3_GB + extra
            rows.append((f"Data gp3 {size} GB", addr, cost, cost))
        elif rtype == "aws_eip":
            cost = PUBLIC_IPV4_HOUR * HOURS
            rows.append(("Public IPv4 (Elastic IP)", addr, cost, cost))  # charged while the instance is stopped too
        elif rtype == "aws_kms_key":
            rows.append(("KMS key", addr, KMS_KEY, KMS_KEY))
        elif rtype == "aws_cloudwatch_metric_alarm":
            rows.append(("CloudWatch alarm", addr, ALARM, ALARM))
        elif rtype == "aws_budgets_budget":
            rows.append(("AWS Budget", addr, BUDGET, BUDGET))
        elif rtype == "aws_nat_gateway":
            rows.append(("NAT Gateway (!)", addr, 0.045 * HOURS, 0.045 * HOURS))
        elif rtype == "aws_flow_log":
            notes.append("VPC flow logs: $0.50/GB ingested; one idle host is typically well under $1/month")
        elif rtype == "aws_dlm_lifecycle_policy":
            notes.append("Snapshots: $0.05/GB-month of changed blocks; a demo-sized host is typically under $1/month")
        elif rtype == "aws_ecr_repository":
            notes.append("ECR: $0.10/GB-month of images kept (newest 5 per image, shared layers); BOS's four images are "
                         "typically under $1/month")
        elif rtype == "aws_codebuild_project":
            notes.append("CodeBuild arm1.small: $0.0034/build-minute, only when a new release is built; one BOS build "
                         "(~15-25 min) is typically under $0.10")
    return rows, sorted(set(notes)), has_scheduler


def main(argv: list[str]) -> int:
    if not argv:
        print(__doc__)
        return 2
    plan = json.load(open(argv[0], encoding="utf-8"))
    markdown = "--markdown" in argv
    rows, notes, has_scheduler = estimate(plan)
    total = sum(r[2] for r in rows)
    office = sum(r[3] for r in rows)

    if markdown:
        print(f"**Estimated cost: ${total:,.2f}/month always on" + (f", ${office:,.2f}/month with office hours**" if has_scheduler else "**"))
        print()
        print(f"us-east-1 on-demand list prices of {PRICE_DATE}; an estimate, not a bill.")
        print()
        print("| Item | Resource | Always on | " + ("Office hours |" if has_scheduler else ""))
        print("|---|---|---:|" + ("---:|" if has_scheduler else ""))
        for item, addr, a, o in rows:
            print(f"| {item} | `{addr}` | ${a:,.2f} | " + (f"${o:,.2f} |" if has_scheduler else ""))
        print(f"| **Total** | | **${total:,.2f}** | " + (f"**${office:,.2f}** |" if has_scheduler else ""))
        if notes:
            print()
            for n in notes:
                print(f"- {n}")
    else:
        print(f"== Cost estimate (us-east-1 on-demand, prices of {PRICE_DATE}; not a bill)")
        for item, addr, a, o in rows:
            print(f"  {item:<26} ${a:>7.2f}" + (f"   office hours ${o:>7.2f}" if has_scheduler else "") + f"   {addr}")
        print(f"  {'TOTAL per month':<26} ${total:>7.2f}" + (f"   office hours ${office:>7.2f}" if has_scheduler else ""))
        print(f"  about ${total / 30:,.2f} per day while it exists")
        for n in notes:
            print(f"  + {n}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
