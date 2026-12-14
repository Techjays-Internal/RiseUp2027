# Security scan summary (before)

| Tool | critical | high | medium | low | info | accepted | fixture |
|---|---|---|---|---|---|---|---|
| checkov | 0 | 0 | 0 | 0 | 0 | 23 | 0 |
| ci-check | 0 | 1 | 10 | 4 | 0 | 0 | 0 |
| gitleaks | 0 | 1 | 0 | 0 | 0 | 0 | 0 |
| gosec | 0 | 16 | 123 | 33 | 0 | 0 | 0 |
| govulncheck | 0 | 0 | 0 | 1 | 0 | 0 | 0 |
| manual | 0 | 3 | 9 | 2 | 0 | 0 | 0 |
| staticcheck | 0 | 0 | 0 | 1 | 6 | 0 | 0 |
| trivy | 3 | 8 | 14 | 10 | 0 | 0 | 56 |

gosec findings suppressed in code with a #nosec reason: 0

| Category | Points | Score | Score without paths under concurrent change |
|---|---|---|---|
| dependencies | 17 | 83 | 83 |
| code | 176 | 0 | 0 |
| secrets | 15 | 85 | 85 |
| iac | 168 | 0 | 0 |
| ci | 27 | 73 | 73 |
| **overall** | | **48.2** | **48.2** |

Open high/critical findings (not fixed, not accepted): 32
- HIGH gosec G703 internal/registry/schema.go:48 Path traversal via taint analysis: os.WriteFile
- HIGH gosec G703 internal/pipeline/remediation.go:142 Path traversal via taint analysis: os.WriteFile
- HIGH gosec G703 internal/pipeline/memory.go:121 Path traversal via taint analysis: os.WriteFile
- HIGH gosec G703 internal/pipeline/changes.go:218 Path traversal via taint analysis: os.WriteFile
- HIGH gosec G703 internal/pipeline/changes.go:207 Path traversal via taint analysis: os.WriteFile
- HIGH gosec G703 internal/github/repo.go:143 Path traversal via taint analysis: os.WriteFile
- HIGH gosec G703 internal/generate/generate.go:347 Path traversal via taint analysis: os.WriteFile
- HIGH gosec G703 internal/build/files.go:49 Path traversal via taint analysis: os.WriteFile
- HIGH gosec G703 internal/generate/generate.go:353 Path traversal via taint analysis: os.Stat
- HIGH gosec G703 internal/tui/apps.go:96 Path traversal via taint analysis: os.ReadFile
- HIGH gosec G703 internal/registry/schema.go:39 Path traversal via taint analysis: os.ReadFile
- HIGH gosec G703 internal/registry/schema.go:47 Path traversal via taint analysis: os.MkdirAll
- HIGH gosec G703 internal/generate/generate.go:344 Path traversal via taint analysis: os.MkdirAll
- HIGH gosec G122 internal/pipeline/changes.go:228 Filesystem operation in filepath.Walk/WalkDir callback uses race-prone path; consider root-scoped AP
- HIGH gosec G122 internal/pipeline/changes.go:176 Filesystem operation in filepath.Walk/WalkDir callback uses race-prone path; consider root-scoped AP
- HIGH gosec G122 internal/github/repo.go:134 Filesystem operation in filepath.Walk/WalkDir callback uses race-prone path; consider root-scoped AP
- HIGH trivy CVE-2026-56864 go.mod golang.org/x/mod v0.38.0 (fixed in 0.40.0)
- HIGH trivy CVE-2026-56865 go.mod golang.org/x/mod v0.38.0 (fixed in 0.40.0)
- HIGH trivy AWS-0053 modules/aws/alb-load-balancer/main.tf Load balancer is exposed to the internet.
- CRITICAL trivy AWS-0054 modules/aws/alb-load-balancer/main.tf Use of plain HTTP.
- CRITICAL trivy AWS-0104 modules/aws/ec2-instance/main.tf A security group rule should not allow unrestricted egress to any IP address.
- HIGH trivy KSV-0014 modules/aws/eks-local-storage/local-path-storage.yaml Root file system is not read-only
- HIGH trivy KSV-0118 modules/aws/eks-local-storage/local-path-storage.yaml Default security context configured
- HIGH trivy AWS-0051 modules/aws/elasticache-redis/main.tf Elasticache Replication Group uses unencrypted traffic.
- HIGH trivy AWS-0136 modules/aws/sns-topic/main.tf SNS topic not encrypted with CMK.
- CRITICAL trivy AWS-0104 modules/aws/vpc-network/main.tf A security group rule should not allow unrestricted egress to any IP address.
- HIGH trivy GCP-0017 modules/gcp/cloudsql-database/main.tf Ensure that Cloud SQL Database Instances are not publicly exposed
- HIGH gitleaks generic-api-key scripts/e2e-aws.sh:26 possible secret (value not shown)
- HIGH ci-check fork-on-self-hosted deploy/github-actions/infra-pilot-apply.yml pull-request events from forks can reach a self-hosted runner
- HIGH manual M-01 internal/triage/tools.go Triage aws_read allowed operations that return credentials or data (eks get-token, ecr get-download-url-for-layer, lambda get-layer-version), a local file write (apigatewayv2 get-export) and flags that change TLS or debug output (--no-verify-ssl, --ca-bundle, --debug, abbreviated --prof/--endpoint)
- HIGH manual M-02 internal/triage/tools.go Triage kubectl_read allowed local file reads (-f, -k, *-template-file), local file writes (--log-file, --cache-dir, --profile-output), another API server via attached -s<url>, and Secrets through versioned kinds (secrets.v1)
- HIGH manual M-03 internal/generate/guard.go HCL guard allowed provisioner/connection blocks and null_resource/terraform_data in AI-written custom.tf: a prompt injection could run commands on the engineer's machine at apply
