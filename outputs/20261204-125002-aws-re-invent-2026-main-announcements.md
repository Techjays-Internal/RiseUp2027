# AWS re:Invent 2026: main announcements

The most recent re:Invent ran 30 Nov – 4 Dec 2026 in Las Vegas. Its theme was moving from building AI agents to running and trusting them at scale: cost, identity, guardrails and security [1][2][3]. These sources were written mid-week, mostly after the Tuesday CEO keynote. Announcements from the Wednesday to Friday keynotes may be missing.

**AI models, chips and infrastructure**
- **Amazon Ergo**: Amazon's first open-weights model, for software engineering and agents. It runs at over 400 output tokens per second on Bedrock using Trainium3, and it is also in Kiro [1][3].
  - One outlet reports a Bedrock price of $1 per million input tokens and $3 per million output tokens.
  - The same outlet reports AWS's internal coding benchmark scores as 65.4 for Ergo against 85.3 for Anthropic's latest model [3].
- **Trainium3SR**: Trainium3 paired with an SRAM-based chip for faster inference, in limited preview. **Trainium4** is due in the second half of 2027 [1][2][3].
- Six new Graviton5 instances and Nitro v7, which is reported at up to 1.6 Tbps of networking [1][3].
- EC2 P7-VeraRubin and P7-Rubin instances, built on Nvidia Vera Rubin [1][3].
- OpenAI's GPT-6 Cyber on Bedrock for eligible customers [2][3].

**Agent trust, governance and cost**
- **AWS Greenlight** (preview): automated reasoning that enforces rules outside the agent, so an agent can't override them [1][2][3].
- **Amazon Bedrock Gateway and smart routing** (gated preview): dollar limits per user, group or role, and automatic model choice per request. AWS claims smart routing cut costs by 40–50% in its own testing [1][3].
- **IAM for agents** and **AWS Assurance** for agent identity and compliance evidence [2][3].
- **AWS Context**: a map of company data for agents, reported as GA [1][2][3].
- **AWS Continuum** adds three new capabilities for agents, live threats and the software supply chain. Penetration testing is GA [1][3].

**Data and analytics**
- **Amazon Athena is now built on DuckDB** (preview), and DuckDB SQL is becoming AWS's common analytics language [1][2][3].

**Developer tools and applications**
- **Amplify rebuilt**, with one-command hosting and backend [1][2].
- **Shared Kiro Crew** for team agent workspaces [1][2].
- **Project C2**, which AWS says found more than 800 bugs across 22 open-source projects [1][2].
- **AWS Quick** expands into office apps (Docs, Sheets, Slides) [1][2].
- **Amazon Connect Customer** gets agentic features [1][2].

**Caveats**
- Status labels and performance figures are mostly AWS's claims or reports of them. Pricing, licence terms and GA dates for many previews are not yet confirmed [3].
- Sources differ slightly on some details. For example, the tracker lists IAM for agents as "not stated", while TecAdmin says preview [2][3].
- I read only the first part of each page, so these lists may be incomplete.

## Sources

1. [AWS re:Invent 2026 News Briefing (About Amazon)](https://www.aboutamazon.com/news/aws/aws-re-invent-2026-ai-news-updates)
2. [AWS re:Invent 2026: Announcement Tracker and Day-by-Day Keynote Guide](https://jamesm.blog/news/aws-reinvent-2026-announcements/)
3. [AWS re:Invent 2026 Announcements: Ergo, Greenlight, DuckDB & More (TecAdmin)](https://tecadmin.net/aws-reinvent-2026-announcements/)
