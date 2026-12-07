# IAM Access Analyzer policy validation

Every policy in this folder was checked with IAM Access Analyzer policy validation (read-only API) on
8 December 2026 at 5:24 PM, in us-east-1:

```sh
aws accessanalyzer validate-policy --policy-type IDENTITY_POLICY --policy-document file://<policy>.json
aws accessanalyzer validate-policy --policy-type RESOURCE_POLICY \
  --validate-policy-resource-type AWS::IAM::AssumeRolePolicyDocument --policy-document file://<trust>.json
```

Placeholders were replaced for the check only (`<account-id>` with the documentation account
`111122223333`, `<github-org>/<deployments-repo>` with `example-org/deployments`, `<environment>` with
`staging`). The committed files keep the placeholders.

## Results

| Policy | Type | Errors | Security warnings | Warnings | Suggestions |
|---|---|---|---|---|---|
| `pipeline-plan-policy.json` | identity | 0 | 0 | 0 | 0 |
| `pipeline-build-policy.json` | identity | 0 | 0 | 0 | 0 |
| `pipeline-apply-policy.json` | identity | 0 | 0 | 0 | 1 |
| `pipeline-apply-data-edge-policy.json` | identity | 0 | 0 | 0 | 1 |
| `llmops-role-policy.json` | identity | 0 | 0 | 0 | 0 |
| `pipeline-plan-trust-policy-github-oidc.json` | trust | 0 | 0 | 1 | 1 |
| `pipeline-trust-policy-github-oidc.json` | trust | 0 | 0 | 1 | 1 |

## Fixed by this validation

| Policy | Finding | Fix |
|---|---|---|
| `pipeline-apply-data-edge-policy.json` | ERROR `INVALID_ACTION`: `cloudfront:CreateDistributionWithTags` does not exist | Removed. The API is authorised by `cloudfront:CreateDistribution` plus `cloudfront:TagResource`, both already listed. |

## Reviewed and kept

| Policy | Finding | Decision |
|---|---|---|
| `pipeline-apply-policy.json` | SUGGESTION `ALLOW_WITH_UNSUPPORTED_TAG_CONDITION_KEY_FOR_SERVICE` (ec2, elasticloadbalancing in `ChangeOnlyInfraPilotResources`) | Some actions matched by `ec2:Delete*` / `ec2:Modify*` and the ELB actions do not support `aws:ResourceTag`, so the tag condition denies them. That is the intended fail-closed direction; the staging deploy-and-destroy check (README, "Known limits") confirms from CloudTrail which actions need their own statement. |
| `pipeline-apply-data-edge-policy.json` | SUGGESTION `ALLOW_WITH_UNSUPPORTED_TAG_CONDITION_KEY_FOR_SERVICE` (servicediscovery) | Same as above: Cloud Map changes without tag support are denied, not widened. |
| both trust policies | WARNING `SPECIFIC_GITHUB_REPO_AND_BRANCH_RECOMMENDED` | The apply role trusts exactly one GitHub environment (`repo:<org>/<repo>:environment:<env>`); environments carry the required-reviewer protection, so a branch claim is not used. The plan role trusts the repository's pull requests and branches by design (read-only role). |
| both trust policies | SUGGESTION `CONFIRM_AUDIENCE_CLAIM_TYPE` | `aud` is compared with `StringEquals` without a set qualifier, as the suggestion recommends; no change. |
