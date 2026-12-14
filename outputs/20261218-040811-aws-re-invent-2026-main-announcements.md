# AWS re:Invent 2026 – main announcements

The most recent re:Invent was held 30 Nov – 4 Dec 2026 in Las Vegas. CEO Matt Garman gave the main keynote on 1 Dec [2]. The theme was running and trusting AI agents at scale. AWS says it announced hundreds of launches, and more than 60,000 people attended in person [1].

**Models and chips**
- **Amazon Ergo** is an open-weights model for coding and agentic work. It runs at over 400 output tokens per second on Bedrock, served on Trainium3, and is also available in Kiro [1]. One secondary source reports pricing of $1 per million input tokens and $3 per million output tokens. It also says Ergo trails Anthropic's newest model on AWS's internal software-engineering benchmark, 65.4 vs 85.3 [2]. Licence terms were unclear in the coverage [2].
- **Trainium3SR** pairs Trainium3 with an SRAM-based chip to speed up inference. It is in limited preview [1][2].
- **Trainium4** is ahead of its performance goals. UltraServers are expected in the second half of 2027 [1][2].
- **Graviton5**: six new instances, plus **Nitro v7** [1]. Nitro v7 offers up to 1.6 Tbps of networking [2].
- **EC2 P7-Rubin and P7-VeraRubin** instances use NVIDIA's Vera Rubin architecture [1].

**Cost and control for agents**
- **Bedrock Gateway** sets dollar budgets for AI spending. **Smart routing** picks a cheaper suitable model per request. Both are in gated preview [1][2]. AWS claims smart routing cut costs by 40–50% in its own testing [2].
- **AWS Greenlight** (preview) uses automated reasoning to enforce rules on agents from outside the agent [1][2]. **IAM for agents** (preview) gives each agent a verifiable identity [2].
- **AWS Continuum**, the security service, gained new capabilities for agents, threats and software supply chain. Penetration testing is generally available. **AWS Assurance** was also launched [2][3].
- **GPT-6 Cyber** from OpenAI is on Bedrock for eligible customers. **Claude Managed Agents** was also announced [2].

**Data and developer tools**
- **Athena powered by DuckDB** (preview). DuckDB SQL is becoming the universal language for AWS analytics [1][2].
- **AWS Context** maps how a company's data connects, and is generally available [1][2].
- Aurora PostgreSQL integration with S3 Tables, plus new Aurora capabilities [3].
- **AWS Amplify** updates, **shared Kiro Crew**, **AWS Emulator** and **Lambda Web Functions** [3].
- **Project C2** found over 800 bugs in open-source software [1].
- Updates to **AWS Quick** and **Amazon Connect** [1].

**Caveats:** Many items are previews or gated previews. Pricing and benchmark figures come from a third-party blog [2], not from AWS. I read only the first part of the pages, which were truncated, so this list is not exhaustive.

## Sources

1. [AWS re:Invent 2026: AI innovations, AWS news and launches (Amazon)](https://www.aboutamazon.com/news/aws/aws-re-invent-2026-ai-news-updates)
2. [AWS re:Invent 2026 Announcements: Ergo, Greenlight, DuckDB & More (TecAdmin)](https://tecadmin.net/aws-reinvent-2026-announcements/)
3. [AWS re:Invent – AWS News Blog](https://aws.amazon.com/blogs/aws/category/events/reinvent/)
