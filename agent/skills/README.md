# Infra agent skill pack

Instructions that turn a general model into our infra agent. They are plain Markdown so a
person can review them, a different agent framework can load them, and changes show up
in code review. `agent/infra_agent/agent.py` loads every file here in name order.

| File | What it tells the agent |
|---|---|
| `01-role-and-never.md` | Who it works for, and what it must never do |
| `02-workflow.md` | The order of work: understand, decide, write, check, plan, review |
| `03-conventions.md` | Naming, tags, backends, versions, secrets: our house style |
| `04-review.md` | The review a person reads before approving |
| `platforms/aws-compose-host.md` | Apps run as a Docker Compose stack on one host (BOS) |
| `platforms/vercel-supabase.md` | Apps on Vercel + Supabase (Irona) |

Every "never" in `01` is also enforced in code (the tools refuse, or `policy_check`
fails), because a rule that lives only in a prompt is a suggestion. Where a rule came
from a mistake the agent made, the file says so.
