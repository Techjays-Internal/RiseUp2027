# infra-pilot skill pack

The repository copy is the source of truth; Claude Code loads it through the
`.claude/skills -> ../skills` link (each skill is a folder with a `SKILL.md`).

| Skill | Week | Use it to |
|---|---|---|
| [infra-agent](infra-agent/SKILL.md) | Week 1 | Know the agent's role, nevers (with enforcement), workflow, conventions, review contract and platform playbooks |
| [infra-deploy](infra-deploy/SKILL.md) | Week 1 (staging and LLM stack added in Week 2) | Run infra-pilot up to approval and hand the apply to the engineer |
| [infra-review](infra-review/SKILL.md) | Week 1 | Explain a plan review before approval; [REVIEW-TEMPLATE.md](infra-review/REVIEW-TEMPLATE.md) is the review contract |
| [terraform-modules](terraform-modules/SKILL.md) | Week 1 | Compose Terraform from the module library ([MODULES.md](terraform-modules/MODULES.md)) |
| [llmops](llmops/SKILL.md) | Week 2 | Fine-tune, compare, publish and serve an open model behind the gateway |
| [infra-triage](infra-triage/SKILL.md) | Week 3 | Alarm → read-only investigation → one approved runbook → re-verify |
