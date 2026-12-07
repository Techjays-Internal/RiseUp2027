# Platform: static site on S3 + CloudFront

## Use this when (evidence)
- The repository is, or builds to, plain files: `index.html` at the root, or a build output
  (`dist/`, `build/`, `out/`, `public/`) from `npm run build`, Hugo, Jekyll, Docusaurus,
  `output: "export"`; no server process and no runtime secrets.
- Cite the build script and the output directory (path:line).

Lesson: `static-site` was first deployed as nginx on ECS behind an ALB (about $67/month, NAT
included) and crashed on a privileged port (`docs/plan-reviews/static-site-2026-12-04.md`,
follow-up "Move static sites to S3 + CloudFront"). Files do not need a container.

## Modules
| Need | Module |
|---|---|
| Private, encrypted, versioned bucket | `s3-bucket` (`kms_key_arn`, `versioning`, `cloudfront_distribution_arns` for origin access control) |
| HTTPS CDN | `cloudfront-distribution` (`origin_type` S3, `default_root_object = "index.html"`, `content_security_policy`) |
| Key | `kms-key` |

Spec: a `bucket` resource and a `cdn` resource with `origin: bucket:<name>`. The bucket stays
private (Conftest IP-006, Checkov); only CloudFront reads it.

## dev vs staging
| Setting | dev | staging | Why |
|---|---|---|---|
| Bucket versioning | on | on | roll back a bad upload |
| Price class | cheapest | as the audience needs | cost |
| Access logging | optional | on | incident review (ENV-006 intent) |
| Custom domain + ACM certificate | none (`*.cloudfront.net`) | when a domain exists; otherwise a staging-scoped register entry | TLS policy |

No NAT, ALB, replicas or autoscaling: ENV-004/005/007/009 have nothing to check.

## Health check
`https://<distribution domain>/` returns 200 with the expected `index.html`.

## Teardown caveats
- Uploading the files is not Terraform-managed (`aws s3 sync <out>/ s3://<bucket>/` by the
  engineer or CI): list it under **Not managed by Terraform**.
- A bucket with objects blocks the destroy unless `force_destroy = true` (dev only).
- CloudFront must be disabled before deletion; the destroy takes several minutes.
