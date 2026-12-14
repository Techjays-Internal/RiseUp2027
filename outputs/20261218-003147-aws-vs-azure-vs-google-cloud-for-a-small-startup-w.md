# AWS vs Azure vs Google Cloud for a small startup web app (partial)

**Partial report** - research stopped early (the cost limit for one run was reached).

## Summary
All three clouds can host a typical small web app. Free offers differ mainly in credit size, duration and what stays free permanently. Google Cloud has the most generous always-free compute for a simple app. AWS has the largest ecosystem. Azure suits Microsoft-centric teams. I found **insufficient evidence** on direct price-per-hour comparisons and on ease of use from hands-on or neutral usability reviews.

## Free tiers and trial credits
- **AWS**: new accounts (created after 15 July 2025) get $100 on sign-up and can earn up to $100 more by completing activities. The Free plan ends after 6 months or when credits run out. You can then upgrade to a paid plan and keep unused credits for up to 12 months from sign-up. The free plan blocks some services, and 30+ services are always free [1]. Accounts created earlier stay on the legacy Free Tier [1].
- **Google Cloud**: $300 credit for 90 days, plus 20+ always-free products [2]. Third-party summaries list an always-free e2-micro VM (US regions), 2M Cloud Run requests a month, 5 GB storage and Firestore's free quota [3][4]. I did not verify these limits on Google's own pages.
- **Azure**: $200 credit for 30 days, 65+ always-free services, and some services free for 12 months [4][5]. Microsoft's page confirms the split between always-free and 12-month-free services. It also says you must move to pay-as-you-go within 30 days to keep the 12-month offers [5].
- Third-party comparison [3] lists Azure's always-free Cosmos DB and SQL Database allowances and 12-month free VMs and Postgres. AWS has no free EC2 or RDS hours on the new plan, so those are paid from credits [3]. This source says its corrections are outstanding, so treat the figures with caution.

## Pricing and hidden costs
I found no verified like-for-like instance pricing. Commonly cited gotchas [3] include:
- AWS: data transfer, NAT gateways and public IPv4 charges.
- GCP: egress charges and Firestore pricing complexity.
- Azure: no spending cap on pay-as-you-go.

Both [3] and [4] advise setting budgets and alerts from day one.

## Startup credit programs
These are worth more than the free tiers [4]:
- AWS Activate: $1,000 up to $5,000 for self-funded founders, up to $200K with an investor or accelerator ID.
- Google for Startups: up to $200K, or up to $350K for AI startups in the Scale tier.
- Microsoft for Startups: up to $150K.

Source [3] says Microsoft's program has no funding requirement, but source [4] does not say this, so I could not confirm it.

## Ease of use
- AWS has the broadest catalogue and the most developers and tutorials (41.8% of developers use it, against 25.1% for Azure and 24.5% for Google Cloud) [4]. This helps with hiring and finding help, but I could not verify that it makes AWS easier to use.
- Azure integrates well with Microsoft 365, GitHub and .NET [4].
- Google Cloud's Cloud Run is a simple container-based option with a generous free allowance [3][4].
- A vendor source (DigitalOcean) argues the big three are more complex than simpler hosts. I did not read that page, so it is not used as evidence.
- No neutral usability test was found. For a standard web app, [4] says any of the three will do. It recommends choosing by team skills, customer requirements and credits you can actually get.

## Caveats
Sources [3] and [4] are third-party blogs, and the AWS and Google figures come from official pages [1][2]. Free-tier terms change often, so verify before signing up.

## Sources

1. [AWS Free Tier update: up to $200 in credits](https://aws.amazon.com/blogs/aws/aws-free-tier-update-new-customers-can-get-started-and-explore-aws-with-up-to-200-in-credits/)
2. [Free Google Cloud features and trial offer](https://docs.cloud.google.com/free/docs/free-cloud-features)
3. [Cloud Free Tier Comparison 2026–2027 (agentdeals)](https://agentdeals.dev/cloud-free-tier-comparison-2026)
4. [AWS vs Azure vs Google Cloud for Startups (2026 Guide)](https://trusteditfirms.com/blog/aws-vs-azure-vs-google-cloud-for-startups/)
5. [Explore Free Azure Services](https://azure.microsoft.com/en-us/pricing/free-services)
