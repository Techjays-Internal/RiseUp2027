#!/usr/bin/env python3
"""CKV_BOS_5 (a plain script, not a checkov check): no BOS production identifier, hard-coded credential or hard-coded
AWS account ID ever appears in our infrastructure.

Why: BOOTCAMP.md: "Never use the BOS AWS account. Don't use the bos AWS profile, or any account, role, instance,
security group or parameter named in this repo." An AI agent that reads docs/AWS-ACCESS.md sees the production account,
instance and security group IDs and may helpfully reuse them. This guard fails the pipeline if any of them shows up in
the project (HCL, tfvars, scripts, workflows) or in a plan JSON. Credentials and account IDs belong in .env (gitignored)
and in TF_VAR_* variables, never in a file.

    python policies/guard.py                     scan the project
    python policies/guard.py plan.json ...       also scan these files
    python policies/guard.py --check-value X     exit 1 if X is a BOS production identifier (scripts/preflight.sh)

Exit 0 clean, 1 with findings. Standard library only.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]  # the project root

# Identifiers of the real BOS servers, as documented in docs/AWS-ACCESS.md, docs/DEV-SERVER.md and deploy/aws/iam/.
FORBIDDEN = {
    r"851725643801": "the BOS production AWS account",
    r"i-0fa616aab53adcd88": "the v1.5 production host",
    r"i-078b3ec10dc6ac45d": "the BOS dev host",
    r"i-03311c616b3fed834": "the SalesOps v1 production host",
    r"sg-0712261c07a115322": "the v1 production security group",
    r"sg-0d3afe0fd528bce96": "the dev host's security group",
    r"vpc-058c82969758434a9": "the BOS account's default VPC",
    r"subnet-04ca7e3ae280cf58b": "the BOS account's default subnet",
    r"policy-00fed015dbf1cf295": "the production DLM policy",
    # The SSM prefixes used as a value (quoted, or in a parameter ARN), not the host directory /opt/salesops-v15/ the
    # deploy script uses on every server, nor file names in comments. The first version matched any "/salesops-v15/"
    # and flagged the user data's /opt path in the dev plan: a false positive, fixed 3 Dec.
    r"[\"']/salesops-v15\b|parameter/salesops-v15\b": "the production SSM prefix",
    r"[\"']/salesops-dev\b|parameter/salesops-dev\b": "the BOS dev server's SSM prefix",
    r"profile\s*=\s*\"bos\"": "the bos AWS profile",
    r"--profile\s+bos\b": "the bos AWS profile",
    r"salesops-prod|bos-db\b": "a production database",
}

# Hard-coded secrets and account IDs (this project's policy: "no hardcoded credentials or account IDs"). Checked in
# source files only; a plan JSON legitimately holds ARNs with the account in them. 000000000000 is the offline plan's
# fake account and is allowed; AWS's documentation examples (the AKIA...EXAMPLE key, 123456789012) are not.
HARDCODED = {
    r"\b(AKIA|ASIA)[0-9A-Z]{16}\b": "an AWS access key ID",
    r"(?i)(secret_key|secret_access_key)\s*[=:]\s*\"?[A-Za-z0-9/+]{30,}": "an AWS secret access key",
    r"(?i)\b(password|token)\s*=\s*\"[^\"$]{8,}\"": "a literal password or token",
    r"(?<![0-9])(?!000000000000)[0-9]{12}(?![0-9])": "a hard-coded AWS account ID (use var.aws_account_id)",
}
HARDCODED_SCANNED = {".tf", ".tfvars", ".hcl", ".sh", ".yml", ".yaml", ".tftpl", ".txt"}

SCANNED = {".tf", ".tfvars", ".hcl", ".sh", ".json", ".yml", ".yaml", ".tftpl"}
SKIPPED_DIRS = ("evidence/", ".git/", ".plans/", "policies/tests/")
# Not committed: provider lock hashes (12-digit runs) and the gitignored backend.hcl, which names YOUR state bucket
# (bos-tfstate-<account>) by design. The guard is about what reaches git; .gitignore keeps these out of it.
LOCAL_ONLY = {".terraform.lock.hcl", "backend.hcl"}
# Files that name the identifiers on purpose: this guard, the policy that refuses the prefixes, docs and fixtures.
ALLOWED = {
    "policies/guard.py",
    ".claude/settings.json",  # denies --profile bos: it has to name it
    "modules/secrets/variables.tf",
    "modules/secrets/README.md",
    "compose/README.md",
    "modules/secrets/tests/secrets.tftest.hcl",  # tests that the module refuses the real prefixes
}


def scan_text(label: str, text: str) -> list[str]:
    findings = []
    rules = dict(FORBIDDEN)
    # Plan JSON legitimately holds ARNs with the (fake or real) account in them; source files never should.
    if Path(label).suffix in HARDCODED_SCANNED:
        rules.update(HARDCODED)
    for number, line in enumerate(text.splitlines(), 1):
        if line.lstrip().startswith(("#", "//")) and not label.endswith(".txt"):
            continue  # comments may cite the real servers to explain why; values may not
        for pattern, what in rules.items():
            if re.search(pattern, line):
                findings.append(f"{label}:{number}: {what}")
    return findings


def main(argv: list[str]) -> int:
    if argv[:1] == ["--check-value"]:
        value = argv[1] if len(argv) > 1 else ""
        hits = [what for pattern, what in FORBIDDEN.items() if re.search(pattern, value) or re.search(pattern, f'"{value}"')]
        if hits:
            print(f"refusing: '{value}' is {hits[0]} (BOOTCAMP.md: never use it)")
            return 1
        return 0
    findings: list[str] = []
    for path in sorted(ROOT.rglob("*")):
        rel = path.relative_to(ROOT).as_posix()
        if not path.is_file() or path.suffix not in SCANNED or rel in ALLOWED:
            continue
        if "/.terraform/" in f"/{rel}" or rel.startswith(SKIPPED_DIRS) or path.name in LOCAL_ONLY:
            continue
        findings += scan_text(rel, path.read_text(encoding="utf-8", errors="replace"))
    for extra in argv:
        path = Path(extra).resolve()
        label = path.relative_to(ROOT.parent).as_posix() if path.is_relative_to(ROOT.parent) else path.name
        findings += scan_text(label, path.read_text(encoding="utf-8", errors="replace"))
    if findings:
        print("CKV_BOS_5 FAILED: BOS production identifiers, credentials or account IDs found in files")
        print("\n".join(f"  {f}" for f in findings))
        return 1
    print(f"CKV_BOS_5 PASSED: no BOS production identifiers, credentials or account IDs in the project{' or the given plan' if argv else ''}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
