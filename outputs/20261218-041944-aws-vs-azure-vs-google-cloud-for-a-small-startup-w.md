# AWS vs Azure vs Google Cloud for a small startup web app

## Summary
All three can host a small web app cheaply. For a small team, the main differences are in the free offers and in how easily each platform lets you run up a surprise bill. Pricing details change often, so check the official pricing pages before you commit. I did not retrieve list prices for individual VMs or databases, so this report compares free offers and startup programs, not per-hour rates.

## Free tiers and credits
| | AWS | Google Cloud | Azure |
|---|---|---|---|
| Signup credit | $100 at signup, plus up to $100 more for completing five onboarding tasks. The free plan ends after 6 months or when the credits run out [1][2]. | $300, valid 90 days [3]. | $200, valid 30 days (third-party summary) [2]. |
| Always-free compute | Lambda: 1M requests/month. No free EC2 hours on new accounts [2]. | One e2-micro VM, 2M Cloud Run requests/month and 2M Cloud Functions invocations/month [2][3]. | Functions: 1M executions/month. Free VMs last 12 months only [2]. |
| Free databases | DynamoDB (25 GB, always free). RDS and Aurora are paid from the credits [2]. | Firestore (1 GB, always free) [2][3]. | Cosmos DB and SQL Database (serverless, limited) are always free. PostgreSQL and MySQL are free for 12 months [2]. |
| Startup programs | Activate, up to $200K [2]. | Up to $200K, or up to $350K for AI startups [3]. | Microsoft for Startups, up to $150K, with no funding requirement [2]. |

Notes:
- AWS accounts created before 15 July 2025 stay on the older free tier [1].
- The AWS free plan blocks some services. If you upgrade to a paid plan, you can still use unused credits for up to 12 months after signup [1].
- After the free period ends, AWS keeps the account for 90 days so you can upgrade [1].

## Ease of use and hidden costs
- **AWS:** It has the broadest service catalog, and the Lambda + DynamoDB serverless stack is well regarded [2]. The costs to watch are data transfer ($0.09/GB after the first 100 GB), NAT gateways (about $32 or more a month) and public IPv4 addresses (about $3.60 a month) [2].
- **Google Cloud:** It is the simplest route to an always-free full stack, using Cloud Run, Firestore and the e2-micro VM [2][3]. Watch egress charges and Firestore pricing, which the source calls confusing [2].
- **Azure:** It suits teams already on .NET, Active Directory or Office 365. Pay-as-you-go has no spending cap [2].
- DigitalOcean is a simpler alternative, with Droplets from $4 a month. It was not part of your question [2].

The ease-of-use comments come from one third-party comparison [2]. They are largely qualitative, and I found no independent usability benchmark.

## Recommendation
- **Cheapest or simplest to start:** Google Cloud. It has the longest trial, the best always-free options for a web app, and a permanent free VM.
- **Largest ecosystem and hiring pool:** AWS. Use the free plan, which stops you being charged, and set a budget alert.
- **Microsoft-centric team, or no investors yet:** Azure. Its startup program is the easiest to qualify for.

## Caveats
- The comparison page [2] says it has "corrections outstanding". Its Azure and AWS figures were updated recently and are not fully verified. I read AWS's and Google's own pages [1][3], but not an official Azure page.
- Free-tier terms change often.

## Sources

1. [AWS Free Tier update: up to $200 in credits (AWS News Blog)](https://aws.amazon.com/blogs/aws/aws-free-tier-update-new-customers-can-get-started-and-explore-aws-with-up-to-200-in-credits/)
2. [Cloud Free Tier Comparison 2026–2027 (agentdeals.dev)](https://agentdeals.dev/cloud-free-tier-comparison-2026)
3. [Google Cloud Free Trial and Free Tier](https://cloud.google.com/free)
