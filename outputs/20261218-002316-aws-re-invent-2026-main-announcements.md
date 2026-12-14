# AWS re:Invent 2026: main announcements

The most recent re:Invent was **re:Invent 2026**, held 30 Nov – 4 Dec in Las Vegas. Matt Garman gave the CEO keynote on 1 Dec [2]. Amazon says it drew more than 60,000 attendees [1]. The theme was running and trusting AI agents at scale, with a focus on cost, identity, guardrails and security [1][2].

**AI models and chips**
- **Amazon Ergo** is an open-weights model for coding and agentic work. It runs at over 400 tokens/sec on Bedrock, served on Trainium3, and is also available in Kiro [1]. TechAdmin reports pricing of $1 per million input tokens and $3 per million output tokens. It also reports that Ergo scored 65.4 on AWS's internal software-engineering benchmark, against 85.3 for Anthropic's latest model [2].
- **Trainium3SR** pairs Trainium3 with an SRAM-based chip for faster inference. It is in limited preview [1][2].
- **Trainium4** is ahead of its performance goals. UltraServers are expected in the second half of 2027 [1][2].
- **Graviton5**: six new instances [1].
- **Nitro v7**: up to 1.6 Tbps networking, per TechAdmin [1][2].
- **EC2 P7-Rubin and P7-VeraRubin** instances use NVIDIA's Vera Rubin architecture [1].

**Cost control and agent trust**
- **Bedrock Gateway** and **smart routing** are in gated preview. They set spending budgets and route each request to a suitable model. AWS claims 40–50% cost savings from routing, per TechAdmin [1][2].
- **AWS Greenlight** (preview) uses automated reasoning to enforce rules on agents from outside the agent [1][2].
- **IAM for agents** gives each agent its own verifiable identity (preview) [2].
- **AWS Continuum** (security) gained new capabilities. Continuum for agents, threats and software supply chain are in preview. Continuum for penetration testing is generally available. **AWS Assurance** was also launched, for compliance evidence [2][3].

**Data and developer tools**
- **Athena is now powered by DuckDB** (preview), and DuckDB SQL is becoming the common language for AWS analytics [1][2].
- **AWS Context** maps how a company's data connects. It is generally available [1][2].
- Aurora PostgreSQL now integrates with S3 Tables [3].
- **Developer tools**: AWS Amplify, shared Kiro Crew, AWS Emulator and Lambda Web Functions [3]. **Project C2** reportedly found over 800 bugs in open source software [1].
- Updates to **AWS Quick** and **Amazon Connect** [1].
- **Third-party models on Bedrock**: GPT-6 Cyber and Claude Managed Agents [2].

**Caveats:** Many items are previews, and pricing and GA dates are mostly unannounced. Pricing and benchmark figures come from a third-party blog (TechAdmin), which said outlets differed on some details, such as the GPT-6 Cyber credits. Amazon's own page is promotional. The full list is far longer ("hundreds of launches") [1].

## Sources

1. [AWS re:Invent 2026: AI innovations, AWS news and launches (Amazon)](https://www.aboutamazon.com/news/aws/aws-re-invent-2026-ai-news-updates)
2. [AWS re:Invent 2026 Announcements: Ergo, Greenlight, DuckDB & More (TechAdmin)](https://tecadmin.net/aws-reinvent-2026-announcements/)
3. [AWS News Blog: re:Invent category](https://aws.amazon.com/blogs/aws/category/events/reinvent/)
