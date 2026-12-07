# AWS re:Invent 2026: main announcements

The most recent re:Invent is **re:Invent 2026** (30 Nov – 4 Dec 2026, Las Vegas). The theme was moving AI agents from pilots to running and trusting them at scale. I read AWS's own news briefing [1] and a third-party tracker [2]. Both were truncated, so the days after the CEO keynote (2 Dec onward) may be missing. Status labels and figures are AWS's claims.

**AI models and chips**
- **Amazon Ergo** is Amazon's first open-weights model, aimed at software engineering and agentic work. AWS says it runs at over 400 output tokens per second on Bedrock using Trainium3, and it is also available in Kiro [1][2].
- **Trainium3SR** pairs Trainium3 with an SRAM-based chip for faster inference. Trainium4 is "exceeding its performance goals" and, per press reports, is due in the second half of 2027 [1][2].
- AWS also announced six Graviton5 instances and Nitro v7, plus EC2 P7-VeraRubin and P7-Rubin instances on NVIDIA's Vera Rubin architecture [1].

**Agent trust and cost**
- **AWS Greenlight** (preview) is an automated-reasoning service that enforces rules outside the agent, so the agent can't override them [1][2].
- Other trust items in the tracker are IAM for agents (a verifiable identity per agent) and AWS Assurance (audit evidence) [2].
- **Amazon Bedrock Gateway and smart routing** (gated preview) set spending limits and pick a model automatically for each request [1][2].
- **AWS Continuum**, the autonomous security service, gained three new capabilities in preview [1][2].

**Data and analytics**
- **Amazon Athena** is now built on DuckDB (preview), and DuckDB SQL is becoming the common language for AWS analytics [1][2].
- **AWS Context** (GA) maps how a company's data connects and what it means, so agents can use it [1][2].
- Aurora branching was highlighted in the Data & AI keynote, but I did not open that recap, so I haven't confirmed the details.
- Smaller launches include S3 Tables streaming ingestion and S3 Intelligent-Tiering as the default storage class [2].

**Developer tools and applications**
- **Amplify** was rebuilt so one command sets up hosting and a backend [1][2].
- **Shared Kiro Crew** gives a team a common agent workspace [1][2].
- **Project C2** combines AI models with automated reasoning. AWS says it found more than 800 bugs across 22 open-source projects [1][2].
- **AWS Quick** added Docs, Sheets and Slides, which move AWS into office software and into competition with Microsoft and Google. The Stack reports a price of $20 per seat per month, which is provisional [1][2].
- **Amazon Connect** gained new agentic features for contact centres [1][2].

**Other details**
- The CEO keynote was given by Matt Garman, with OpenAI's Sam Altman as a guest. GPT-6 Cyber on Bedrock was announced for eligible customers [2].
- Yahoo Finance reportedly said Amazon plans to sell ready-to-use Trainium systems, and later hardware for customers' own data centres from late 2027 [2].


## Sources

1. [AWS re:Invent 2026 News Briefing (About Amazon)](https://www.aboutamazon.com/news/aws/aws-re-invent-2026-ai-news-updates)
2. [AWS re:Invent 2026: Announcement Tracker and Day-by-Day Keynote Guide](https://jamesm.blog/news/aws-reinvent-2026-announcements/)
