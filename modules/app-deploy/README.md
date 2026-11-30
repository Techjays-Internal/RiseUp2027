# app-deploy

An SSM Command document, `<name>-app`, that runs on the BOS host:

- `action=preflight` is read-only. It checks that the host is in the state BOS's deploy script expects:
  - first boot finished
  - `server.env` names this environment's prefix
  - the sandbox overlay is present
  - Docker works and the data volume is mounted
  - at least 5 GB is free
  - the host can read its own parameters, and cannot read any other environment's (`other_env_prefixes`) (the per-environment IAM scoping,
    tested on the live host)
- `action=deploy` runs the preflight, then hands off to BOS's `salesops-v15-deploy.sh` as `bos`. That script clones the
  four BOS service repos using GitHub deploy keys that only the BOS team can grant. Without them, the action stops
  with exit code 3 and changes nothing.

```hcl
module "app" {
  source           = "../../modules/app-deploy"
  name             = "bos-dev"
  ssm_prefix       = module.secrets.parameter_prefix
  other_env_prefixes = ["/bos-staging", "/bos-preview"] # roots compute this from envs/
  region           = var.region
}
```

Run it with `make app-preflight-dev` or `make app-deploy-dev` (`scripts/app.sh`). Both need your sandbox credentials,
and the output is saved after sanitising to `evidence/deployments/`.

Why it isn't a Terraform provisioner: an application deploy has to be re-runnable on its own. A failed deploy must not
mark the host tainted, and a plan should describe infrastructure, not a build (DECISIONS.md D37).
