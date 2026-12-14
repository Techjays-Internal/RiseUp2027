# AWS re:Invent 2026: main announcements

**Summary.** The most recent re:Invent ran 30 Nov–4 Dec 2026 in Las Vegas. Its theme was running and trusting AI agents at scale. Amazon says it brought more than 60,000 attendees in person [1]. Some details below come from third-party recaps, and AWS had not announced pricing or GA dates for several preview items [2].

**Main announcements**
- **Amazon Ergo** is AWS's open-weights model for coding and agentic work. It runs at over 400 output tokens/s on Bedrock using Trainium3, and it is also available in Kiro [1].
  - Third-party recaps report pricing of $1 per million input tokens and $3 per million output tokens. They also report 1.1T total parameters with 55B active [2][3].
  - AWS's own benchmark has Ergo trailing the newest closed models, at 65.4 against 85.3 for Anthropic's latest [2].
- **Chips and compute**
  - Trainium3SR pairs Trainium3 with an SRAM-based chip for faster inference (limited preview). Reports say it runs Ergo at up to 2,200 tokens/s in a "turbo mode" [1][2].
  - Trainium4 is ahead of its performance goals, with UltraServers expected in 2H 2027 [2][3].
  - Six new Graviton5 instances, Nitro v7 (up to 1.6 Tbps networking), and EC2 P7-Rubin and P7-VeraRubin instances on NVIDIA Vera Rubin [1][2].
- **Agent trust and governance**
  - AWS Greenlight (preview) uses automated reasoning to enforce plain-language rules from outside the agent [1][2].
  - IAM for agents gives each agent its own identity, and AWS Assurance collects compliance evidence [2][3].
  - AWS Continuum, the security service, gained new capabilities covering agents, threats, supply chain and pen testing [1][2].
- **Cost control.** Bedrock Gateway (dollar budgets per user, group or app) and smart routing are in gated preview. AWS reports 40–50% cost savings in its testing [1][2].
- **Data and analytics.** Athena is now powered by DuckDB (preview). AWS Context, a map of how company data connects, is generally available. Aurora branching is in preview [1][3].
- **Partners.**
  - Claude can run on-premises through AWS AI Factories. Claude Managed Agents on Bedrock is in preview.
  - OpenAI's GPT-6 Cyber is available to eligible customers on AWS, and GPT-6.2 Cyber is coming to Bedrock [2][3].
- **Productivity and developer tools.** Updates to AWS Quick (Docs, Sheets and Slides), Amazon Connect, Amplify, shared Kiro Crew, and Project C2. AWS says Project C2 found over 800 bugs in open-source software [1][3].

**Caveats.** Many items are previews. Details such as pricing, parameter counts and credit amounts come from secondary recaps. These sources differ on some points, for example the exact credit amounts, and the Ergo licence terms were unclear [2]. Check AWS's official blogs for final specifications.

## Sources

1. [AWS re:Invent 2026: AI innovations, AWS news and launches (Amazon)](https://www.aboutamazon.com/news/aws/aws-re-invent-2026-ai-news-updates)
2. [AWS re:Invent 2026 Announcements: Ergo, Greenlight, DuckDB & More (TecAdmin)](https://tecadmin.net/aws-reinvent-2026-announcements/)
3. [AWS re:Invent 2026 Announcements: Full Recap (Tech Research Online)](https://techresearchonline.com/news/aws-reinvent-announcements/)
