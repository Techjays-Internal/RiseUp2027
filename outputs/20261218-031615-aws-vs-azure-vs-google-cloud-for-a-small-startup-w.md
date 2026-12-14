# AWS vs Azure vs Google Cloud for a small startup web app (limited verification)

**Caveat:** My page-fetching tool failed with network errors on every attempt. I could not read any page in full, so none of this is verified against a page I read, and I cite no sources. The points below come only from search-result snippets, plus general background knowledge that I flag as such. Check each figure on the providers' own pricing pages before relying on it.

## Free tiers and credits (from search snippets)
- **AWS:** For accounts created after 15 July 2025, AWS moved to a credit-based Free Tier. New customers get $100 in credits at sign-up and can earn up to $100 more by completing onboarding tasks (EC2, RDS, Lambda, Bedrock, Budgets). That totals up to $200. Snippets from AWS's own announcement and from Neowin and dev.to describe this. A free plan lasts up to 6 months, and the headline mentions a catch. I did not confirm what the catch is.
- **Azure:** Microsoft's page says 12 months of popular services free, 65+ services always free, and $200 credit for the first 30 days.
- **Google Cloud:** Google's page says new customers get $300 in credit (a third-party guide says 90 days). The Always Free tier has no expiry. A third-party guide lists an e2-micro VM, 2M Cloud Run requests per month, 1 GB Firestore and 1 TB of BigQuery queries.

## Pricing
I found no verified price comparison. Generally, the three clouds charge similar on-demand rates for small VMs. For a small startup, cost depends more on the managed database, bandwidth and load balancer than on compute. Serverless and container options (Lambda, Azure App Service or Container Apps, Cloud Run) scale to near zero. This is background knowledge, not something I verified here.

## Ease of use
I found no verified evidence. General background knowledge, unverified:
- **Google Cloud** is often seen as the simplest for deploying a container (Cloud Run).
- **Azure** suits teams already on Microsoft and .NET tooling, and App Service is easy to use.
- **AWS** has the widest service range and the largest community, but it has the steepest learning curve.

## Recommendation (tentative)
For a small web app, the practical choice is probably the platform your team already knows. Whichever you pick, set budget alerts. The startup-credit programs are worth checking, and I did not verify any of them. DigitalOcean also markets itself as a simpler alternative, but that claim comes from the vendor's own article.

Evidence quality is insufficient for firm conclusions on pricing or ease of use.

## Sources

_No reliable sources were found._
