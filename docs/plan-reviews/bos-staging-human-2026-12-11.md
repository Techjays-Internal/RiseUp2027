# Plan review: bos-staging, 11 December 2026

| Field | Value |
|---|---|
| Plan | create, 44 resources; staging profile: EC2 termination protection, detailed monitoring, t4g.large, operator IP only |
| Engineer corrections carried from dev | bootcamp compose overlay (not the production one), port 80 limited to the operator IP; plus for staging: removed the AI's commands that wrote the production Caddyfile onto the host |
| Approval 1 | typed by the engineer (`method: tui`, 12:50 PM IST): [record](../approvals/bos-staging/20261211T071735Z.json) |
| Approval 2 (destroy) | typed by the engineer (`method: tui`, 1:35 PM IST): [record](../approvals/bos-staging/20261211T075315Z.json) |

## What happened
| Step | Result |
|---|---|
| First apply | partial: the account reached its Elastic IP quota (`AddressLimitExceeded`) while 3 other stacks were running; the dev stacks were destroyed to free addresses |
| Re-plan | blocked by CKV_AWS_382 (host security group allowed all outbound). Fixed in the module: outbound limited to TCP 443/80 (`modules/aws/ec2-compose-host`, test added). The re-plan still saw the old rule on the security group the partial apply had created |
| Destroy (typed approval) | 35/35 destroyed at 1:36 PM IST; the agent turned EC2 termination protection off first (new teardown step, first live use) |
| Live redeploy | not repeated (time box). BOS ran live and healthy in dev the same day (`bos-human-2026-12-11.md`); staging is evidenced by its plan, gates, review and the two typed approvals |
