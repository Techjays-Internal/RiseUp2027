#!/usr/bin/env python3
"""Generate the module index of the Terraform library (skills/terraform-modules/MODULES.md).

One row per module under modules/aws/* and modules/gcp/* (folders starting with "_" are skipped):
path, purpose, required inputs, notable optional inputs and outputs. Everything is read from the
module's own files: purpose from README.md (first paragraph) or the leading comment of main.tf,
inputs from variables*.tf, outputs from outputs*.tf. No Terraform binary or network is needed.

Usage:
  scripts/gen-module-index.py            # rewrite skills/terraform-modules/MODULES.md
  scripts/gen-module-index.py --check    # exit 1 if the committed index is stale (for CI)
  scripts/gen-module-index.py --tables modules/aws/vpc-network   # print README Inputs/Outputs tables
"""
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "skills" / "terraform-modules" / "MODULES.md"

# Purpose for modules that have neither a README nor a leading comment in main.tf.
FALLBACK_PURPOSE = {
    "aws/cloudfront-distribution": "CloudFront distribution in front of an S3 bucket (origin access control) or a custom origin, HTTPS-only.",
    "aws/dynamodb-table": "DynamoDB table with KMS encryption, point-in-time recovery and optional deletion protection.",
    "aws/ecs-cluster": "ECS cluster for Fargate services, with Container Insights.",
    "aws/ecs-service": "Fargate service with its task definition, roles, encrypted log group, secrets from Secrets Manager, service discovery or Service Connect, optional ALB target group.",
    "aws/elasticache-redis": "ElastiCache Redis replication group in private subnets with encryption at rest and in-transit TLS with an auth token (default).",
    "aws/kms-key": "Customer-managed KMS key with rotation and an alias; pass key_arn to every module that accepts kms_key_arn.",
    "aws/rds-database": "RDS instance (PostgreSQL, MySQL or MariaDB) in private subnets: encrypted, generated password, backups, enhanced monitoring, optional Multi-AZ and deletion protection.",
    "aws/s3-bucket": "Private S3 bucket: public access blocked, versioning, KMS encryption, TLS-only policy.",
    "aws/sagemaker-endpoint": "SageMaker real-time inference endpoint.",
    "aws/secretsmanager-secrets": "Secrets Manager secrets: generated random values or provided values (e.g. connection URLs), KMS encrypted.",
    "aws/sns-topic": "Encrypted SNS topic (standard or FIFO) with SQS and Lambda subscriptions and a TLS-only policy.",
    "aws/sqs-queue": "Encrypted SQS queue (standard or FIFO) with a dead-letter queue.",
}

# Inputs worth surfacing even though they are optional (security, sizing, environment shape).
NOTABLE = [
    "kms_key_arn", "kms_key_name", "public_subnets", "nat_gateway_per_az", "azs", "az_count",
    "region", "location", "zone", "internet_facing", "deletion_protection", "multi_az",
    "desired_count", "replicas", "target_group_arn", "service_connect_namespace", "namespace_id",
    "secrets", "secret_values", "gateway_endpoints", "certificate_arn", "private_endpoint",
    "network", "stateful", "dead_letter_target_arn", "subnet_ids", "security_group_ids",
    # Scaling (variables_scale.tf): optional, off by default.
    "autoscaling_max_count", "deployment_circuit_breaker", "max_allocated_storage", "read_replica_count",
    "shards", "provisioned_concurrent_executions", "cluster_autoscaler", "metrics_server", "hpa_max_replicas",
]


def blocks(text, kind):
    """Yield (name, body) for each top-level `<kind> "<name>" { ... }` block."""
    for m in re.finditer(r'^%s\s+"([^"]+)"\s*\{' % kind, text, re.M):
        depth, i = 0, m.end() - 1
        in_str = False
        while i < len(text):
            c = text[i]
            if c == '"' and text[i - 1] != "\\":
                in_str = not in_str
            elif not in_str:
                if c == "{":
                    depth += 1
                elif c == "}":
                    depth -= 1
                    if depth == 0:
                        break
            i += 1
        yield m.group(1), text[m.end():i]


def attr(body, key):
    """Top-level attribute value (first line only) of a block body, or None."""
    depth = 0
    for line in body.splitlines():
        s = line.strip()
        if depth == 0:
            m = re.match(r'%s\s*=\s*(.*)$' % key, s)
            if m:
                return m.group(1).strip()
        depth += s.count("{") + s.count("[") - s.count("}") - s.count("]")
    return None


def unquote(v):
    if v and len(v) >= 2 and v[0] == '"' and v[-1] == '"':
        return v[1:-1].replace('\\"', '"')
    return v


def read_tf(mod, pattern):
    return "\n".join(p.read_text() for p in sorted(mod.glob(pattern)))


def variables(mod):
    out = []
    for name, body in blocks(read_tf(mod, "variables*.tf"), "variable"):
        out.append({
            "name": name,
            "type": attr(body, "type") or "any",
            "default": attr(body, "default"),
            "description": unquote(attr(body, "description") or ""),
            "sensitive": attr(body, "sensitive") == "true",
        })
    return out


def outputs(mod):
    out = []
    text = read_tf(mod, "outputs*.tf")
    for m in re.finditer(r'^output\s+"([^"]+)"\s*\{(.*)$', text, re.M):
        name, rest = m.group(1), m.group(2)
        if rest.strip().endswith("}"):  # one-line form: output "x" { value = ... }
            desc = ""
        else:
            body = next((b for n, b in blocks(text[m.start():], "output") if n == name), "")
            desc = unquote(attr(body, "description") or "")
        out.append({"name": name, "description": desc})
    return out


def purpose(mod):
    readme = mod / "README.md"
    if readme.exists():
        paras = [p.strip() for p in readme.read_text().split("\n\n")]
        for p in paras:
            if p and not p.startswith(("#", "```", "|", "-")):
                return " ".join(p.split())
    main = mod / "main.tf"
    if main.exists():
        lines = []
        for line in main.read_text().splitlines():
            if line.startswith("#"):
                lines.append(line.lstrip("# ").strip())
            else:
                break
        if lines:
            return " ".join(lines)
    return FALLBACK_PURPOSE.get(f"{mod.parent.name}/{mod.name}", "(no README or leading comment in main.tf)")


def first_sentence(s, limit=160):
    s = s.replace("|", "\\|")
    m = re.match(r"(.+?\.)(\s|$)", s)
    s = m.group(1) if m else s
    return s if len(s) <= limit else s[: limit - 1].rstrip() + "…"


def index():
    rows = []
    for cloud in ("aws", "gcp"):
        for mod in sorted((ROOT / "modules" / cloud).iterdir()):
            if not mod.is_dir() or mod.name.startswith("_"):
                continue
            vs, os_ = variables(mod), outputs(mod)
            req = [v["name"] for v in vs if v["default"] is None]
            opt = [v["name"] for v in vs if v["default"] is not None and v["name"] in NOTABLE]
            ins = ", ".join(f"`{n}`" for n in req) or "none"
            if opt:
                ins += "; optional: " + ", ".join(f"`{n}`" for n in opt)
            outs = ", ".join(f"`{o['name']}`" for o in os_) or "none"
            tests = "yes" if (mod / "tests").is_dir() else "no"
            if not (mod / "main.tf").exists() and not vs:
                ins, outs = "(module has no Terraform source yet)", "-"
            rows.append(f"| `{cloud}/{mod.name}` | {first_sentence(purpose(mod))} | {ins} | {outs} | {tests} |")
    head = [
        "# Module library index",
        "",
        "<!-- Generated by scripts/gen-module-index.py from modules/*/*/{README.md,main.tf,variables*.tf,outputs*.tf}. Do not edit by hand. -->",
        "",
        "Source in generated roots: `MODULES/<cloud>/<name>` (rewritten by infra-pilot), or a relative path such as",
        "`../../modules/aws/vpc-network` in hand-written roots. **Required inputs** have no default and must be set;",
        "optional inputs listed here are the ones that change security or environment shape. Read the module's",
        "`variables.tf` for the full, typed list before using any input.",
        "",
        "| Module | Purpose | Inputs (required; optional notable) | Outputs | Tests |",
        "|---|---|---|---|---|",
    ]
    return "\n".join(head + rows) + "\n"


def tables(mod):
    mod = (ROOT / mod).resolve() if not pathlib.Path(mod).is_absolute() else pathlib.Path(mod)
    print("## Inputs\n\n| Name | Type | Default | Description |\n|---|---|---|---|")
    for v in variables(mod):
        d = "required" if v["default"] is None else f"`{v['default']}`"
        print(f"| `{v['name']}` | `{v['type']}` | {d} | {v['description'].replace('|', '/')} |")
    print("\n## Outputs\n\n| Name | Description |\n|---|---|")
    for o in outputs(mod):
        print(f"| `{o['name']}` | {o['description'].replace('|', '/')} |")


def main(argv):
    if len(argv) == 2 and argv[0] == "--tables":
        tables(argv[1])
        return 0
    text = index()
    if argv == ["--check"]:
        if not OUT.exists() or OUT.read_text() != text:
            print(f"{OUT.relative_to(ROOT)} is stale: run scripts/gen-module-index.py", file=sys.stderr)
            return 1
        return 0
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(text)
    print(f"wrote {OUT.relative_to(ROOT)} ({text.count(chr(10)) - 11} modules)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
