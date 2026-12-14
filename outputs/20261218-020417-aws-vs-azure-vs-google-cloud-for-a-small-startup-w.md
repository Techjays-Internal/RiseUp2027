# AWS vs Azure vs Google Cloud for a small startup web app

**Partial report** - research stopped early (the cost limit for one run was reached).

## Summary
All three clouds offer new-customer credits, but the terms differ a lot. Google has the largest trial credit and the best ongoing free tier for a small web app. AWS has the broadest service range and an open startup program. Azure has a 12-month free VM and a startup program that doesn't require funding. I found no hard pricing comparison for real workloads, so ongoing paid pricing is **insufficient evidence** beyond the one Azure example below.

## Free tiers and credits
| | AWS | Google Cloud | Azure |
|---|---|---|---|
| New-customer credit | $100 at sign-up, plus up to $100 more for completing five onboarding tasks. Free plan lasts up to 6 months or until credits run out [1][2] | $300 for 90 days [3][2] | $200 for 30 days [2][4] |
| Ongoing free usage | 30+ always-free services within monthly limits, for example Lambda with 1M requests a month [1][2] | 20+ products. Includes one e2-micro VM a month (3 US regions only), Cloud Run with 2M requests a month, 5 GB of storage, and Cloud Functions with 2M invocations [3][2] | 65+ always-free services, for example Functions with 1M requests a month. Also 12 months of 750 hours on B1s, B2pts v2 and B2ats v2 VMs [2] |
| Free VM? | None named. A server draws on credit until the free plan closes [2] | Yes, e2-micro, with limits [2] | Yes, for 12 months only. After that a B1s costs about $7.59 a month (Linux, East US) [2] |
| Startup programs | AWS Activate, up to $100K, open to any startup [4] | Up to $200K, or $350K for AI startups. Funded tiers need Pre-Seed to Series A funding, and you can't have had more than $5K in past credits [4][3] | Founders Hub, up to $150K, no funding required. Staged release of credits was not confirmed [4] |

Notes on the table:
- AWS's free plan is a credit-based model for accounts created after 15 July 2025. Older accounts keep the legacy free tier [1].
- The free plan blocks some enterprise services. You can upgrade at any time, and unused credits stay usable for up to 12 months from sign-up [1].
- Google's trial account closes automatically when the credit or the 90 days run out, so you won't be billed unless you upgrade [4].
- On Azure, if you don't move to pay-as-you-go within the 30-day window, the account and services are disabled [2].
- The Azure free credit can't be spent on Marketplace purchases [4].

## Ease of use
This is the weakest-evidenced area, so treat it as tentative.
- One review says AWS has so many services that a small team can get lost [4].
- Google's trial is described as the lowest-risk for avoiding surprise bills [4].
- Azure suits teams already on the Microsoft stack [4].
- I found no hands-on usability test or benchmark. A "start with Google Cloud or AWS" suggestion comes from a single blog [4].
- Managed options such as Cloud Run, Lambda and Azure Functions all have always-free request allowances [2][3]. I did not verify how easy each is to set up.
- If you want simple, predictable pricing, DigitalOcean is a different kind of provider that the review [4] suggests, but I could not confirm its terms.

## Caveats
- Free-tier terms change often. Two of my sources are third-party blogs [2][4], and the AWS and Google pages are the primary sources [1][3].
- I did not fetch Azure's own pricing page, so Azure figures come from secondary sources [2][4].
- I found no like-for-like paid pricing for a typical small web app (VM, database, bandwidth). That is insufficient evidence.

## Bottom line
- **Google Cloud:** the best trial credit and the best ongoing free tier for a small app.
- **AWS:** the broadest ecosystem, with a short free window of up to 6 months.
- **Azure:** a free VM for the first year, and the startup program for bootstrapped founders.
- **Ease of use:** no clear winner from the evidence I gathered.

## Sources

1. [AWS Free Tier update: New customers can get started with up to $200 in credits](https://aws.amazon.com/blogs/aws/aws-free-tier-update-new-customers-can-get-started-and-explore-aws-with-up-to-200-in-credits/)
2. [Cloud Free Tiers Compared (2026): AWS, Google Cloud, Azure, Oracle](https://devshot.co/blog/cloud-free-tiers-compared)
3. [Free Trial and Free Tier Services and Products | Google Cloud](https://cloud.google.com/free)
4. [Best Cloud Hosting for Startups 2026: AWS vs GCP vs Azure](https://thetechhacker.com/2026/11/20/best-cloud-hosting-startups/)
