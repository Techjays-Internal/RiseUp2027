# aws-github-deploy-role

A role GitHub Actions assumes through OIDC (no stored AWS keys) that can run commands on
one host only: the design of BOS's `salesops-dev-github-ops` and `salesops-v15-github-ops`
(deploy/aws/iam/). The trust names one exact subject; wildcards fail validation.

```hcl
module "deploy_role" {
  source         = "../../../modules/aws-github-deploy-role"
  name           = "bos-dev"
  github_subject = "repo:my-org/bos-v1.5:ref:refs/heads/dev"
  instance_arn   = module.host.instance_arn
  allow_start    = true
}
```
