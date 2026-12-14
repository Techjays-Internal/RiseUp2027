# AWS vs Azure vs Google Cloud for a small startup web app (partial)

**Partial report** - research stopped early (the cost limit for one run was reached).

## Summary
I only had time to check the free-tier offers on each provider's official pages. I found **insufficient evidence** on actual pricing (compute, database or bandwidth rates) and on ease of use. I did not read any independent benchmark or review, so I can't rank the three providers on those points.

## Free tiers and credits (verified from official pages)
| | New-customer credit | Always-free |
|---|---|---|
| **AWS** | Up to $200: $100 at sign-up and up to $100 more for exploring key services. On the Free plan the account closes after 6 months or when credits run out, whichever is first. A Paid plan gives access to all services and is also eligible for up to $200 in credits [1]. | 30+ services within monthly limits, on both plans [1] |
| **Azure** | $200 credit for the first 30 days. Some services are free for 12 months. Customers must move to pay-as-you-go within 30 days to keep the 12-month free services [2][3]. | Azure's pages describe 65+ always-free services [3]. Its other page says 40+, so the sources disagree on the count [4]. |
| **Google Cloud** | $300 credit valid for 90 days. You keep any unused credit if you upgrade to a paid account. The credit can't be used for some AI services [5]. | 20+ always-free products within monthly limits [5] |

Notes:
- The AWS free plan is limited to select services. It closes automatically, so it works as a trial rather than a long-term free host [1].
- Google's free trial billing account is closed and its resources are stopped if you don't upgrade within 90 days or you spend the $300 [5].
- The Google Cloud docs page shows dates in late 2026, so it appears current.
- The AWS details come from the official AWS page [1]. A Grokipedia page I read agrees with them, but it is a weak source and I did not rely on it.

## What I could not verify
- Pricing comparison for a typical small web app (VM or container, managed database, egress): insufficient evidence.
- Ease of use (console, deployment tooling, learning curve): insufficient evidence. I would check each provider's simple app-hosting options (for example Cloud Run, Azure App Service or AWS Lightsail/App Runner) and independent reviews before deciding.

## Takeaway from the evidence so far
For short-term trial credit alone, Google Cloud offers the most ($300 over 90 days). AWS and Azure each offer $200 but on shorter windows: 6 months for AWS and 30 days for Azure. This is not a recommendation, because I have no pricing or usability evidence.

## Sources

1. [AWS Free Tier](https://aws.amazon.com/free/)
2. [Create free services with Azure free account (search lead; not fetched)](https://azure.microsoft.com/en-us/pricing/free-services/)
3. [Explore free Azure services](https://azure.microsoft.com/en-us/pricing/free-services/)
4. [Azure free account (search snippet)](https://azure.microsoft.com/en-us/pricing/free-services/)
5. [Free Google Cloud features and trial offer](https://docs.cloud.google.com/free/docs/free-cloud-features)
