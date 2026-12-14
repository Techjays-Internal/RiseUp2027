# Review format

The review is what the person approves. Keep it short and plain; cite path:line for
every claim about the repo. Never state prices or free tiers you weren't given: say
"check current pricing".

```
# <app>-<env>: infrastructure review
**Platform:** … (and why, with evidence)
**Verdict:** GO / GO WITH CONDITIONS / NO-GO, in one line

## What gets created
table: module or resource | purpose | cost note

## How this environment differs from <reference env>
table: setting | reference | this env | why
(only when another environment of the app exists)

## Wired automatically

## Values a person must fill
each one: what it is and the exact command to set it (never a value). For GCP-side
apps these are the IDs in secrets.txt as `make secret ID=<id>`, and write_env_file
rejects a review whose list doesn't match secrets.txt.

## Repo rules
each deploy rule that bears on infrastructure, data or access, with path:line:
enforced how, a condition on the person, or "not applicable" and why

## Not managed by Terraform
each step with its command, in the order to run them

## Left at code default
## Skipped

## Checks
validate; policy (errors fixed, warnings with their EXCEPTIONS.md status); plan result
or why it did not run

## Assumptions and open questions
```
