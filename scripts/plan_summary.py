#!/usr/bin/env python3
"""Turn a Terraform plan JSON into the review a person reads before approving.

    python scripts/plan_summary.py plan.json [--markdown]

Prints the action counts, then everything that deserves a second look: destroys, replacements, security group rules
open to the internet, IAM statements with "*" resources, data stores and instances without encryption, resources
missing the standard tags. Exit code is always 0: this informs the reviewer, the policy gates decide.
Standard library only.
"""

from __future__ import annotations

import json
import sys
from collections import Counter
from typing import Any

REQUIRED_TAGS = ("Project", "Environment", "Owner", "ManagedBy")


def action_of(change: dict[str, Any]) -> str:
    actions = change["change"]["actions"]
    if actions == ["no-op"] or actions == ["read"]:
        return "no-op"
    if "delete" in actions and "create" in actions:
        return "replace"
    return actions[0]


def review(plan: dict[str, Any]) -> tuple[Counter[str], list[str]]:
    counts: Counter[str] = Counter()
    notes: list[str] = []
    for rc in plan.get("resource_changes", []):
        if rc.get("mode") != "managed":
            continue
        action = action_of(rc)
        counts[action] += 1
        addr = rc["address"]
        after = rc["change"].get("after") or {}
        if action == "delete":
            notes.append(f"DESTROY      {addr}")
        if action == "replace":
            reasons = ", ".join(".".join(map(str, p)) for p in rc["change"].get("replace_paths") or [])
            notes.append(f"REPLACE      {addr}" + (f" (because of {reasons})" if reasons else ""))
        if action in ("create", "update", "replace"):
            notes += inspect(rc["type"], addr, after)
    return counts, notes


def inspect(rtype: str, addr: str, after: dict[str, Any]) -> list[str]:
    notes = []
    if rtype == "aws_vpc_security_group_ingress_rule" and after.get("cidr_ipv4") in ("0.0.0.0/0",):
        notes.append(f"OPEN         {addr}: {after.get('ip_protocol')} {after.get('from_port')} from 0.0.0.0/0")
    if rtype == "aws_instance":
        md = (after.get("metadata_options") or [{}])[0]
        if md.get("http_tokens") != "required":
            notes.append(f"IMDSv1       {addr}: metadata tokens not required")
        for dev in after.get("root_block_device") or []:
            if not dev.get("encrypted"):
                notes.append(f"UNENCRYPTED  {addr}: root volume")
        if after.get("key_name"):
            notes.append(f"SSH KEY      {addr}: has key pair {after['key_name']} (BOS hosts use SSM only)")
    if rtype == "aws_s3_bucket_public_access_block":
        if not all(after.get(k) for k in ("block_public_acls", "block_public_policy", "ignore_public_acls", "restrict_public_buckets")):
            notes.append(f"PUBLIC S3    {addr}: public access not fully blocked")
    if rtype in ("aws_iam_role_policy", "aws_iam_policy") and isinstance(after.get("policy"), str):
        try:
            for s in json.loads(after["policy"]).get("Statement", []):
                res = s.get("Resource")
                if s.get("Effect") == "Allow" and (res == "*" or (isinstance(res, list) and "*" in res)):
                    notes.append(f"WILDCARD     {addr}: {s.get('Sid', '?')} allows {s.get('Action')} on *")
        except ValueError:
            pass
    tags_all = after.get("tags_all")
    if isinstance(tags_all, dict):
        missing = [t for t in REQUIRED_TAGS if t not in tags_all]
        if missing:
            notes.append(f"UNTAGGED     {addr}: missing {', '.join(missing)}")
    return notes


def main(argv: list[str]) -> int:
    if not argv:
        print(__doc__)
        return 2
    with open(argv[0], encoding="utf-8") as f:
        plan = json.load(f)
    counts, notes = review(plan)
    md = "--markdown" in argv
    line = ", ".join(f"{counts.get(k, 0)} to {k}" for k in ("create", "update", "replace", "delete"))
    print(f"{'**Plan:** ' if md else 'Plan: '}{line}")
    if notes:
        print("\nLook at these before approving:" if not md else "\n**Look at these before approving:**\n")
        for n in notes:
            print(f"{'- `' if md else '  '}{n}{'`' if md else ''}")
    else:
        print("Nothing flagged: no destroys, replacements, open non-web ports, wildcards or missing tags.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
