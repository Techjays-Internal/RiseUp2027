# AWS vs Azure vs Google Cloud for a small startup web app

**Summary:** All three can host a small web app. For a tiny, unfunded team, Google Cloud (Cloud Run plus its permanent free tier) is probably the lowest-risk and simplest start. AWS has the broadest ecosystem and the most mature serverless stack. Azure is best if you use Microsoft tools or want startup credits without raising funding. I could not retrieve official pricing pages, because my search tool failed. The figures below come from secondary sources and may be out of date, so check them against each provider's pricing page.

**Free tiers and trial credits** (from [1][3])
- **AWS:** New accounts since July 2025 get a "Free plan" of $100 in credits, plus up to $100 more for trying services. It lasts up to 6 months. Most new customers need no credit card. The old 12-month free tier no longer applies to new accounts [3]. Always-free items include Lambda (1M requests/month), DynamoDB (25 GB) and CloudFront (1 TB transfer). EC2 and RDS have no free hours of their own and are paid from the credits [1].
- **Google Cloud:** The trial is $300 for 90 days, and the account closes itself instead of billing you unless you upgrade manually [3]. The always-free tier includes one e2-micro VM, Cloud Run (2M requests/month), Firestore and 5 GB of storage. One source says this is the only permanent free VM among the three [1].
- **Azure:** The trial is $200 for 30 days, plus 12 months of selected free services. These include small B-series VMs and Postgres/MySQL Flexible Server. Always-free items include Functions, Cosmos DB and SQL Database serverless [1][3]. One source warns that pay-as-you-go has no spending cap [1].

**Startup credit programs** (from [1][3])
- **AWS Activate:** Up to $100K, and open to any startup. One source says up to $200K.
- **Google for Startups:** Up to $200K, or $350K for AI startups. The larger tiers need pre-seed to Series A funding.
- **Microsoft for Startups Founders Hub:** Up to $150K with no funding required. The staged release of credits was not confirmed [3].

**Pricing gotchas** (from [1])
- AWS: data transfer (about $0.09/GB after the free allowance), NAT gateways at $32+/month, and public IPv4 addresses at about $3.60/month.
- Google Cloud: egress fees and confusing Firestore pricing.
- Azure: no spending cap.

**Ease of use**
- I found no rigorous usability benchmark. The sources are opinion-based, and one is from a competitor (DigitalOcean).
- Common themes: AWS has 200+ services, and a small team can get lost in them [2][3]. Google has largely moved toward Cloud Run for serverless containers [2]. Azure integrates well with Microsoft 365, Windows and .NET [2].
- Simple managed options exist on each platform: Cloud Run on Google, Container Apps on Azure, and Fargate or Lambda on AWS [2].
- The DigitalOcean article argues that its flat pricing is simpler than any of the three. That is a vendor claim [1][2].

**Caveats:** One source is flagged "corrections outstanding" [1]. The two comparison sources are secondary and one is a vendor. Another source says its AWS free-plan details need checking against AWS's own pages [3]. The AWS end-of-plan behavior is also described differently: one source says the account is erased 90 days after the plan closes unless you upgrade, and another says AWS isn't clear [1][3].

## Sources

1. [Cloud Free Tier Comparison 2026–2027 (agentdeals.dev)](https://agentdeals.dev/cloud-free-tier-comparison-2026)
2. [Comparing AWS, Azure, and GCP for Startups in 2026 (DigitalOcean)](https://www.digitalocean.com/resources/articles/comparing-aws-azure-gcp)
3. [Best Cloud Hosting for Startups 2026 (TheTechHacker)](https://thetechhacker.com/2026/11/20/best-cloud-hosting-startups/)
