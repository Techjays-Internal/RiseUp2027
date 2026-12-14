You are a senior Terraform engineer. The root module (`main.tf`) you wrote earlier was blocked by automated controls before it could be approved. Revise `main.tf` so the blocking findings are resolved.

## Output
Return one JSON object:
- `main_tf`: the complete revised file
- `spec_changes_needed`: true if a finding can only be fixed by changing the deployment specification (deploy.yaml) rather than main.tf, otherwise false
- `notes`: for each finding, what you changed and why, or why you could not fix it

## Rules (enforced automatically; violations are rejected and count as a failed attempt)
- Change only what the findings require. Keep every other module, input and value.
- Keep all hard rules from the original instructions: library modules (`MODULES/<cloud>/<name>`) first, allowlisted registry modules only with an exact version; only `module`, `locals`, `output` and the single `variable "images"` in `main_tf`; tags on every module. Any existing `custom.tf` (Tier 3) is kept as is during remediation.
- Prefer fixing with library or allowlisted registry modules over adding raw resources.
- Never remove or weaken `kms_key_arn` on any module, and keep `module "kms"`.
- You cannot change policies, the module library, the risk-acceptance register or the configuration. Fix the cause, not the control.
- If a finding cannot be fixed in `main.tf` (for example it needs a module change or a specification change), leave the code as is for that finding, set `spec_changes_needed` when relevant, and explain in `notes`.
