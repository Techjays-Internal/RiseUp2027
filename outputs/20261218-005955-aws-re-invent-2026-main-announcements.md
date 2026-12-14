# AWS re:Invent 2026: main announcements

**Summary:** The most recent re:Invent was re:Invent 2026 in Las Vegas. It ran from Nov 30 to Dec 4, 2026 [2]. Its theme was running and trusting AI agents at scale. Amazon says it launched "hundreds" of products and that more than 60,000 people attended [1].

**Headline announcements**
- **Amazon Ergo** is an open-weights model for coding and agent workflows. It runs at more than 400 tokens per second on Bedrock using Trainium3, and it is also available in Kiro [1]. Per a third-party recap, it has 1.1T parameters (55B active) and a 1M-token context window. It costs $1 per million input tokens and $3 per million output tokens on Bedrock [2]. An AWS executive acknowledged it isn't as strong as the best closed models [2].
- **AWS Greenlight (preview)** is an automated-reasoning service. It turns plain-language rules into hard limits that keep agents within bounds [1][2].
- **Agent security and governance:**
  - IAM identities for individual agents.
  - AWS Assurance, which collects compliance evidence.
  - New AWS Continuum capabilities for the software supply chain, threats and agents [2][3].
- **Amazon Bedrock Gateway and smart routing (gated preview)** let companies cap AI spending and route each request to the cheapest suitable model. AWS reports early results of 40–50% lower cost at similar quality [1][2].
- **Chips and compute:**
  - Trainium3SR, an inference system that pairs Trainium3 with an SRAM-based chip.
  - Six new Graviton5 instances and Nitro v7.
  - EC2 P7 instances built on NVIDIA Vera Rubin.
  - Trainium4 is still due in the second half of 2027. It is now said to be on track for about 10x the compute of Trainium3 [1][2].
- **Data and databases:**
  - Athena is now powered by DuckDB.
  - AWS Context, a shared map of a company's data, is generally available.
  - Aurora gained branching and other agent-ready features (preview) [1][2][3].
- **Partners:**
  - Claude can now run inside customers' own data centers through AWS AI Factories.
  - Claude Managed Agents is in preview on Bedrock.
  - The OpenAI partnership expanded to include GPT-6 Cyber [2].
- **Developer and business tools:**
  - Shared Kiro Crew for teams.
  - AWS Amplify updates.
  - AWS Emulator.
  - Project C2, which found more than 800 bugs in open-source software.
  - AWS Quick Docs, Sheets and Slides.
  - New agentic features in Amazon Connect [1][2][3].

**Caveats:** Many of the launches are previews or gated previews. The Ergo specs, pricing and partner details come from a third-party recap [2]. I only read the first part of that recap and of Amazon's own page, so some announcements may be missing. The details match between Amazon's pages [1][3] and the recap [2], but I didn't check them against anything else.

## Sources

1. [AWS re:Invent 2026: AI innovations, AWS news and launches (Amazon)](https://www.aboutamazon.com/news/aws/aws-re-invent-2026-ai-news-updates)
2. [AWS re:Invent 2026 Announcements: Full Recap (Tech Research Online)](https://techresearchonline.com/news/aws-reinvent-announcements/)
3. [AWS News Blog: re:Invent category](https://aws.amazon.com/blogs/aws/category/events/reinvent/)
