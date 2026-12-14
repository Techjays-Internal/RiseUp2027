# Main announcements at AWS re:Invent 2026 (the most recent re:Invent)

**Scope:** The most recent re:Invent as of 2026-12-18 is re:Invent 2026 (Las Vegas, held around the start of December 2026). Amazon says it drew more than 60,000 customers and partners in person [1]. The overarching theme was agents: AWS CEO Matt Garman called agents "the new super users of AWS," and the focus was on cost, trust and security as barriers to moving agents past pilots [2][3].

**Key announcements**

*Models and chips*
- **Amazon Ergo:** an open-weights reasoning model for software engineering and agentic workflows, served on Trainium3 at over 400 output tokens/sec on Bedrock and available in Kiro [1]. Monte Carlo's recap lists pricing of $1/M input and $3/M output tokens, with weights on Hugging Face and SageMaker, and an "Ergo Turbo" in limited preview [4]. The AWS blog describes Ergo as generally available on Bedrock [2].
- **Trainium3SR:** a Trainium3 system paired with an SRAM-based chip to speed up inference [1]. Trainium4 is reported as exceeding performance goals ahead of a 2027 launch [1][4].
- **Compute:** six new Graviton5 instances and Nitro v7 [1]; EC2 P7-VeraRubin UltraServers and P7-Rubin instances based on NVIDIA's Vera Rubin architecture [1].

*Inference and cost control*
- **Amazon Bedrock Gateway** (gated preview): per-user/team/app dollar budgets enforced before requests reach a model, with Okta/Entra ID/IAM sign-in, and changes logged in CloudTrail [1][2].
- **Smart routing in Bedrock** (gated preview): routes requests to cheaper or more capable models; AWS reports 40–50% lower inference cost at comparable quality in early results, which are vendor figures [2].
- **AgentCore observability cost visibility** and **Fleet cost in AWS Agent Registry** (both preview); AgentCore evaluator prices cut 10x (built-in) and 3x (custom) [2].

*Agent trust and governance*
- **"Trust in depth"** framework [1][4].
- **AWS Greenlight** (preview): automated-reasoning service that keeps agents within rules defined outside the agent [1][4].
- **IAM for Agents** and per-agent identities; **AWS Assurance** for audit evidence [4].
- **Fleet view in AWS Agent Registry** across the organization [2].

*Data and analytics*
- **Amazon Athena powered by DuckDB** (public preview): AWS claims up to 2x faster and up to 50% cheaper on queries over 100 GB. These are vendor numbers, not independent benchmarks [3][4]. DuckDB Scales, Duck Labs joining AWS, and DuckDB support for EMR and Redshift were also covered [3][4].
- **AWS Context** is now generally available: a semantic layer mapping business data for agents [1][3].
- **AWS System Tables** (metadata from 20 services as Iceberg tables in S3 Tables) [3].
- **Aurora:** database branching for PostgreSQL, data groups, MySQL cluster groups, and PostgreSQL-to-S3 Tables replication, all in preview [3].

*Security and apps*
- **AWS Continuum** added Continuum for Agents, Software Supply Chain, and Threats (all preview) [1][4].
- **AWS Quick** updates, including Quick Docs (preview December 2026) and Sheets/Slides (early 2027), plus an HP collaboration and Kiro integration [1][3].
- **AWS Ops Agent** (GA), the renamed and expanded DevOps Agent [3].
- **Amazon Connect Customer** agentic capabilities [1]; **Project C2** (agentic AI plus automated reasoning; over 800 bugs found across 22 open-source projects) [1].

**Caveats and conflicting evidence**
- Several sources are secondary. Monte Carlo is a vendor blog, and builder.aws.com is a community-hosted recap. I relied on Amazon's own roundup and AWS's ML blog for the core claims, and used the secondary sources only for details (e.g., pricing, Garman quotes) that Amazon's pages did not state.
- Availability status differs across sources. Ergo is described as GA on Bedrock by the AWS blog, while Monte Carlo describes Ergo Turbo as limited preview. Greenlight, Gateway, and smart routing are preview-only.
- Some items have no official announcement page (e.g., AWS Data Grants, which is in development), and the builder.aws.com recap notes that.
- Vendor performance claims (Athena, Ergo throughput, routing savings) have not been independently verified.

## Sources

1. [AWS re:Invent 2026: AI innovations, AWS news and launches (Amazon)](https://www.aboutamazon.com/news/aws/aws-re-invent-2026-ai-news-updates)
2. [re:Invent 2026 recap: control AI costs and govern agent fleets (AWS Machine Learning Blog)](https://aws.amazon.com/blogs/machine-learning/reinvent-2026-recap-control-ai-costs-and-govern-agent-fleets-with-amazon-bedrock-agentcore-and-strands/)
3. [AWS re:Invent 2026 Data & AI Keynote: what was announced (builder.aws.com)](https://builder.aws.com/content/3MxF6Q3oUMigIelb03zsXYkaIxB/aws-reinvent-2026-data-and-ai-keynote-what-was-announced)
4. [AWS Re:Invent 2026 Keynote Recap (Monte Carlo, vendor blog)](https://montecarlo.ai/blog-aws-reinvent-2026-keynote)
