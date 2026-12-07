# AWS vs Azure vs Google Cloud for a small startup web app (partial)

**Partial report** - research stopped early (the cost limit for one run was reached).

## Summary
For a small startup, all three clouds price similarly at small scale. The main differences are in the free offers, the hidden costs and the startup credit programs. Ease of use is the weakest part of this report: I found no neutral usability evidence, so I make no ease-of-use ranking (insufficient evidence).

## Free tiers and trials
- **AWS:** New accounts (created after 15 July 2025) get $100 in credits at sign-up plus up to $100 more for completing five tasks. The free plan ends after 6 months or when the credits run out, whichever comes first. Some services are unavailable on the free plan. You can upgrade to a paid plan and keep unused credits for up to 12 months from sign-up. Accounts created before that date stay on the legacy free tier [1]. Always-free services include Lambda (1M requests/month) and DynamoDB (25 GB) [2].
- **Google Cloud:** $300 in credit for new customers, plus 20+ always-free products [3]. The free limits include:
  - one e2-micro VM per month
  - 2M Cloud Run requests per month
  - 5 GB of Cloud Storage
  - 1 GB of Firestore
  - 1 TB of BigQuery queries per month

  A third-party source says the 90-day trial and the free VM apply only in certain US regions [2].
- **Azure:** Free services are split into 12-month offers for new customers and always-free offers. The 12-month offers require you to move to pay-as-you-go within 30 days of the trial [4]. A third-party summary lists a $200 credit for 30 days, small B-series VMs free for 12 months, and always-free Cosmos DB and SQL Database allowances [2]. I could not verify these figures on Azure's own page, because the fetched text omitted the details.

## Pricing
- A third-party comparison (Spendark) says on-demand Linux compute is within about 5–10% across the three. It credits GCP with automatic sustained-use discounts, which it puts at 8–15% cheaper for small teams [5].
- The same source says a managed PostgreSQL instance (2 vCPU, 4 GB) costs about $50–65/month on all three [5].
- Egress per GB, per the same source: AWS $0.09, Azure $0.087, GCP $0.12. Heavy data transfer can erase GCP's compute savings [5].
- Azure is claimed to be cheapest for Windows/.NET and SQL Server workloads through Hybrid Benefit [5].
- Hidden costs on AWS include NAT gateways and public IPv4 addresses [2]. The same source says Azure pay-as-you-go has no spending cap [2].

## Startup credit programs
These figures come from a third-party source [2] and are not verified with the vendors, except Google's, which Google's own page confirms [3].
- AWS Activate: up to $200K.
- Google for Startups: up to $200K, or $350K for AI startups [3].
- Microsoft for Startups: up to $150K, with no funding requirement.

## Ease of use
Insufficient evidence. Third-party summaries suggest:
- AWS has the broadest service catalog and the strongest serverless ecosystem.
- GCP offers the simplest always-free path (Cloud Run plus Firestore).
- Azure suits Microsoft shops.

These are opinions from vendor-adjacent or commercial sites, not benchmarks.

## Caveats
- The comparison sites [2][5] are commercial blogs. [2] states its own "corrections outstanding", and some of its figures may be stale.
- I did not read any fully neutral benchmark.

## Rough recommendation
This is tentative. For a minimal budget, GCP's always-free Cloud Run is the easiest to run at $0. AWS suits you if you want the broadest service range. Azure suits you if you use .NET or Microsoft tooling. In every case, set budget alerts.

## Sources

1. [AWS Free Tier update: up to $200 in credits](https://aws.amazon.com/blogs/aws/aws-free-tier-update-new-customers-can-get-started-and-explore-aws-with-up-to-200-in-credits/)
2. [Cloud Free Tier Comparison 2026–2027 (agentdeals.dev)](https://agentdeals.dev/cloud-free-tier-comparison-2026)
3. [Google Cloud Free Trial and Free Tier](https://cloud.google.com/free)
4. [Explore free Azure services](https://azure.microsoft.com/en-us/pricing/free-services)
5. [GCP vs AWS vs Azure: Cheapest Cloud for Startups (Spendark)](https://spendark.com/blog/gcp-vs-aws-vs-azure-startups/)
