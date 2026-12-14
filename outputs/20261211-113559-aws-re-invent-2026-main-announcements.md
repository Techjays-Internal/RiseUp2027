# AWS re:Invent 2026: main announcements

The most recent re:Invent was **re:Invent 2026**, held 30 Nov – 4 Dec 2026 in Las Vegas. Amazon says it drew over 60,000 attendees in person [1]. The theme was putting AI agents into production: capacity, inference, cost and trust [1][2].

**Keynote-by-keynote highlights**
- **Tue 1 Dec, CEO keynote (Matt Garman)** [2][3]:
  - **Amazon Ergo** is an open-weight coding and agent model, available on Hugging Face and Bedrock.
    - Bedrock pricing is $1 per million input tokens and $3 per million output tokens.
    - It runs at over 400 tokens per second on Trainium3.
    - One source gives 1.1T parameters with 55B active and a 1M-token context. Both sources note it trails the best closed models [2][3].
  - **AWS Greenlight** (preview) turns plain-language rules into hard limits enforced outside the agent.
  - **IAM for agents** and **AWS Assurance**.
  - **AWS Continuum** security extensions. Penetration testing is generally available and the rest are in preview or gated preview [2].
  - **Bedrock Gateway** and **smart routing** (gated preview), which set dollar budgets and route to cheaper models. AWS claims 40–50% savings [2][3].
  - **Chips and compute:**
    - Trainium3SR is in limited preview. Ergo "turbo mode" on it is reported at up to 2,200 tokens per second.
    - Trainium4 is due in the second half of 2027. One source says it is now on track for 10× the compute of Trainium3.
    - NVIDIA Vera Rubin P7 instances, Graviton5 instances and Nitro v7 were also announced [1][2][3].
  - **Expanded OpenAI partnership**: GPT-6 Cyber for eligible customers. One source says GPT-6.2 Cyber is coming to Bedrock with $25M in credits, while the other says only that reports on credit amounts differ [2][3].
- **Wed 2 Dec, data and AI keynote** [3]:
  - Claude running on-premises via **AWS AI Factories**.
  - **Claude Managed Agents** on Bedrock (preview).
  - **Aurora branching** (preview).
  - **AWS Context** (GA).
  - **DuckDB-powered Athena** (preview), with DuckDB also coming to EMR and Redshift.
- **Mon 30 Nov, developer keynote**: AWS Quick Docs, Sheets and Slides, AI-native documents [3]. Other launches listed by Amazon were a new Amplify, shared Kiro Crew, Project C2 (800+ bugs found in open-source software) and Amazon Connect agentic features [1].
- **Thu 3 Dec, technical innovations keynote**: AWS says it cut data-center build times from about 30 months to about 12, plus a Trainium4 update [3].

**Caveats:** Many launches are previews or gated previews. Pricing, benchmark and credit figures come mostly from third-party blogs [2][3] and differ in places, such as the OpenAI credit details. Amazon's own page is a live briefing that I could only read in part, so this list is not exhaustive. AWS said it unveiled "hundreds" of launches [1].

## Sources

1. [AWS re:Invent 2026: AI innovations, AWS news and launches (Amazon)](https://www.aboutamazon.com/news/aws/aws-re-invent-2026-ai-news-updates)
2. [AWS re:Invent 2026 Announcements: Ergo, Greenlight, DuckDB & More (TecAdmin)](https://tecadmin.net/aws-reinvent-2026-announcements/)
3. [AWS re:Invent 2026 Announcements: Full Recap of Every Major Launch (Tech Research Online)](https://techresearchonline.com/news/aws-reinvent-announcements/)
