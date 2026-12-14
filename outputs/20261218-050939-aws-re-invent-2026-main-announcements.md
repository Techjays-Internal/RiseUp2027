# AWS re:Invent 2026: main announcements

**Summary.** The most recent re:Invent was 2026 (Las Vegas, keynotes from Dec 1). The theme was running and trusting AI agents at scale. AWS announced hundreds of launches and drew 60,000+ attendees [1]. The next event is Nov 29 – Dec 3, 2027 [2]. All three sources are AWS or Amazon properties, so there is no independent review here, and I couldn't search for third-party coverage.

**Models and AI chips**
- **Amazon Ergo** is an open-weights agentic reasoning model for software engineering. It runs at over 400 tokens/sec on Trainium3 in Bedrock [1]. Pricing is $1 per million input tokens and $3 per million output tokens. Ergo Turbo, in limited preview on Trainium3 SR, reaches 2,200 tokens/sec [3].
- **Trainium3SR** pairs Trainium3 with an SRAM-based chip to speed up inference. Trainium4 is due in H2 2027 [1][3].
- **Nvidia and Graviton.** EC2 P7 Vera Rubin UltraServers and P7-Rubin instances were announced. AWS also announced Graviton5 instances and Nitro v7 [1][3]. AWS plans to deploy 2 million more Nvidia GPUs over two years [3].
- **OpenAI.** GPT-6 Cyber is available on Bedrock [3].

**Agent governance, cost and trust**
- **AWS Greenlight** (preview) is an automated-reasoning service that keeps agents within set bounds [1][2].
- **Bedrock Gateway** and smart routing (gated preview) provide cost controls. Per the keynote summary, Gateway can enforce dollar budgets per user, group or application [1][3].
- **AWS IAM for Agents** gives each agent its own verifiable identity. Others in this area are CloudTrail agent attribution, CloudWatch Omni and AWS Assurance for compliance evidence [2][3].

**Data**
- **Athena** is now powered by DuckDB, and DuckDB SQL becomes the common dialect across AWS analytics. The sources claim up to 2x faster queries at lower cost. EMR and Redshift support is coming [1][3].
- **AWS Context** is a shared business-knowledge layer for agents. The keynote summary says it reached general availability [1][3].
- **Aurora PostgreSQL** now integrates with S3 Tables [2].

**Security, developer tools and applications**
- **AWS Continuum** is autonomous security. It is generally available, with new preview capabilities for the supply chain, agents and threats [1][3].
- **Project C2** found over 800 bugs across 22 open-source projects [1].
- **Kiro** got shared memory and team workspaces ("Kiro Crew") and central governance [1][2].
- **Other launches:** AWS Ops Agent, Amplify full-stack app building, updates to AWS Quick and Amazon Connect, and Forward Deployed Engineering [1][2].

**Caveat:** Some details differ slightly between sources. For example, Context is described as GA in one and without a status in the others. Check the AWS blogs for the final status of each launch.

## Sources

1. [AWS re:Invent 2026: AI innovations, AWS news and launches (Amazon)](https://www.aboutamazon.com/news/aws/aws-re-invent-2026-ai-news-updates)
2. [AWS re:Invent 2026 | The Premier Cloud and AI Conference](https://aws.amazon.com/events/reinvent/)
3. [AWS re:Invent 2026 Matt Garman Keynote Summary (AWS Builder Center)](https://builder.aws.com/content/3MuavBixZrml5VzhC5KhjHYyF8g/aws-reinvent-2026-matt-garman-keynote-summary)
