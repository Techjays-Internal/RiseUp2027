# AWS re:Invent 2026: main announcements

**Summary.** The most recent re:Invent was 2026. It ran in Las Vegas from Nov 30 to Dec 4. The theme was running and governing AI agents at scale. AWS says it announced hundreds of launches [1][3]. Several items are previews, so check each one's status before relying on it.

**Headline announcements**
- **Amazon Ergo** is an open-weights frontier model for coding and agentic work. It is generally available on Bedrock at $1 per million input tokens and $3 per million output tokens. It runs at more than 400 tokens per second on Trainium3. A "turbo mode" reaching 2,200 tokens per second is in limited preview [1][2]. One third-party recap lists it as 1.1T parameters (55B active) and downloadable from Hugging Face [3]. AWS's benchmark comparisons against Kimi K3.1 Pro and Opus 5.5 are the company's own claims [2].
- **AWS Greenlight** (preview) uses automated reasoning to turn a company's policies into deterministic rules. These rules are enforced outside the agent. It comes with **IAM for agents**, **AWS Assurance** for compliance evidence, and **CloudWatch Omni** with agent experiments [2][3].
- **Amazon Bedrock Gateway** (limited preview) sets budgets and cost controls by user, group and model. **Smart routing** picks a model per request [1][2].
- **Chips and infrastructure.**
  - Trainium3SR is an inference system that pairs Trainium3 with an SRAM-based chip.
  - Trainium4 is due in 2027 and is reported to be exceeding its performance goals.
  - AWS announced six new Graviton5 instances and Nitro v7.
  - It launched EC2 P7-VeraRubin UltraServers and P7-Rubin instances, built on NVIDIA Vera Rubin [1][3].
- **Data and analytics.**
  - Athena is now powered by DuckDB (preview). DuckDB SQL is becoming the common language for AWS analytics.
  - AWS Context (GA) maps how a company's data connects.
  - Aurora branching (preview) makes instant database copies for testing [1][3].
- **Partners.**
  - Claude can run inside customers' own data centers via AWS AI Factories.
  - Claude Managed Agents on Bedrock is in preview.
  - The OpenAI partnership expanded, with GPT-6 Cyber available now and GPT-6.2 Cyber coming to Bedrock [3].
- **Developer, security and productivity tools.**
  - Kiro Crew is a shared team feature.
  - AWS Amplify was updated.
  - Project C2 reportedly found more than 800 bugs in open-source software.
  - AWS Continuum is the autonomous security service, with three new capabilities.
  - AWS Quick got updates, including Docs, Sheets and Slides.
  - Amazon Connect added agentic features [1][3].

**Caveats.** The sources are AWS's own pages [1][2] and one secondary recap [3]. I didn't find an independent critical analysis. Ergo's performance and cost comparisons come from AWS. Some details, such as parameter counts and the 40–50% cost-savings figure, appear only in the secondary recap [3]. I read only the first part of each page, because the fetch tool truncated them, so some announcements are not covered here.

## Sources

1. [AWS re:Invent 2026 News Briefing (Amazon)](https://www.aboutamazon.com/news/aws/aws-re-invent-2026-ai-news-updates)
2. [AWS builds for more ambitious agents (AWS News Blog)](https://aws.amazon.com/blogs/aws/aws-builds-for-more-ambitious-agents/)
3. [AWS re:Invent 2026 Announcements: Full Recap (Tech Research Online)](https://techresearchonline.com/news/aws-reinvent-announcements/)
