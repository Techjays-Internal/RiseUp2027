# Security scan summary (after)

| Tool | critical | high | medium | low | info | accepted | fixture |
|---|---|---|---|---|---|---|---|
| checkov | 0 | 0 | 0 | 0 | 0 | 20 | 0 |
| gosec | 0 | 8 | 52 | 21 | 0 | 0 | 0 |
| manual | 0 | 0 | 1 | 0 | 0 | 2 | 0 |
| staticcheck | 0 | 0 | 0 | 0 | 6 | 0 | 0 |
| trivy | 0 | 3 | 8 | 6 | 0 | 15 | 56 |

gosec findings suppressed in code with a #nosec reason: 52

| Category | Points | Score | Score without paths under concurrent change |
|---|---|---|---|
| dependencies | 0 | 100 | 100 |
| code | 125 | 0 | 98 |
| secrets | 0 | 100 | 100 |
| iac | 89 | 11 | 67 |
| ci | 0 | 100 | 100 |
| **overall** | | **62.2** | **93.0** |

Open high/critical findings (not fixed, not accepted): 11
- HIGH gosec G404 internal/pipeline/scale.go:112 Use of weak random number generator (math/rand or math/rand/v2 instead of crypto/rand)
- HIGH gosec G703 internal/pipeline/remediation.go:142 Path traversal via taint analysis: os.WriteFile
- HIGH gosec G703 internal/pipeline/memory.go:121 Path traversal via taint analysis: os.WriteFile
- HIGH gosec G703 internal/pipeline/changes.go:218 Path traversal via taint analysis: os.WriteFile
- HIGH gosec G703 internal/pipeline/changes.go:207 Path traversal via taint analysis: os.WriteFile
- HIGH gosec G703 internal/build/files.go:49 Path traversal via taint analysis: os.WriteFile
- HIGH gosec G122 internal/pipeline/changes.go:228 Filesystem operation in filepath.Walk/WalkDir callback uses race-prone path; consider root-scoped AP
- HIGH gosec G122 internal/pipeline/changes.go:176 Filesystem operation in filepath.Walk/WalkDir callback uses race-prone path; consider root-scoped AP
- HIGH trivy KSV-0014 modules/aws/eks-local-storage/local-path-storage.yaml Root file system is not read-only
- HIGH trivy KSV-0118 modules/aws/eks-local-storage/local-path-storage.yaml Default security context configured
- HIGH trivy AWS-0051 modules/aws/elasticache-redis/main.tf Elasticache Replication Group uses unencrypted traffic.
