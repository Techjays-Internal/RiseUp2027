# AWS vs Azure vs Google Cloud for a small startup web app (2026)

## Summary

- **Cheapest to start with for a low-traffic app: Google Cloud.** Its always-free allowances include 2 million Cloud Run requests per month plus CPU and memory, and 1 e2-micro VM. Cloud Run also scales to zero, so an idle app can cost nothing [3][6]. The main caveat is that these are per-product limits, not a general free compute pool.
- **Most predictable always-on option: Azure App Service.** Its free F1 tier is only for trials and is not supported for production. The paid Basic B1 tier is the cheapest always-on plan. Microsoft's own price table did not render the dollar figures, so I could not verify the exact B1 price [5].
- **AWS has the broadest service catalogue, but the free offer is time-limited.** New accounts get up to $200 in credits and a Free plan that lasts up to 6 months. Over 30 services are always free [1]. AWS is the most involved to set up for a beginner, and a common pattern is S3 + CloudFront, API Gateway + Lambda, and DynamoDB [8]. That is a community guide, not an official source.
- **Free tiers are not a long-term hosting plan.** Plan for a small monthly bill from the start. Watch egress, NAT gateways, and public IPv4 charges, which are the usual surprises [7][8].

## Free tiers

| | AWS | Azure | Google Cloud |
|---|---|---|---|
| New-account credit | Up to $200: $100 at signup plus up to $100 for activities. Credits expire 6 months from account creation per the FAQ, though another section says 12 months [1][8] | $200 credit for the first 30 days [2][4] | $300 credit for new customers. You are not charged until you upgrade [3] |
| Time-limited free services | Free plan lasts up to 6 months or until credits run out, whichever is first [1] | 12 months of popular free services for new accounts only [2] | None stated beyond the credit [3] |
| Always-free services | Over 30 services with monthly free usage [1] | 65+ services are always free [2] | 20+ products, including Cloud Run, e2-micro, Cloud Storage, Firestore, Cloud Build [3] |
| Relevant for a web app | Service-by-service limits are on the Free Tier page. I did not verify the specific limits | App Service F1: 60 CPU-minutes/day, 1 GB RAM, no SLA, not for production [5] | Cloud Run: 2M requests/month; 180k–240k vCPU-seconds and 360k–450k GiB-seconds, depending on billing mode [6]. e2-micro VM: 1 per month [3] |

**Expiry risk.** On AWS, when the Free plan ends, the account is suspended. AWS keeps data for 90 days and then permanently erases it if you do not upgrade [1]. Azure free-account services and quantities expire after 12 months, and unused free quantities do not roll over month to month [4]. Google's free-tier limits do not expire, though they can change [3].

## Pricing for a small web app

- **Serverless / scale-to-zero (Google Cloud Run).** Billing is per vCPU-second, GiB-second and request. Default active CPU is $0.000024 per vCPU-second and memory is $0.0000025 per GiB-second, with $0.40 per million requests. Committed-use discounts are available if you keep instances warm [6].
- **Always-on PaaS (Azure App Service).** Pay-as-you-go is per plan tier. Basic B1 is 1 core and 1.75 GB RAM, and there is no SLA on free or shared plans [5]. Savings plans and reservations do not apply to Basic [5].
- **Managed PostgreSQL (list prices, one comparison dated 19 Oct 2026).** For a 4 vCPU / 16 GB single-zone instance with 100 GB storage: Google Cloud SQL about $219/month, AWS RDS about $258/month, Azure Database for PostgreSQL about $271/month. High-availability setups roughly double the instance cost on AWS and Google [7]. Startups usually run much smaller instances than this example.
- **Egress and networking.** Google's default Premium Network Tier is the most expensive of the three for the first 10 TB/month. Azure offers a cheaper "Internet" routing option at $0.08/GB after 100 GB. AWS NAT Gateway charges $0.045/hour plus $0.045/GB processed. Google Cloud NAT has the same per-GiB charge [7].
- **Committed discounts.** Google applies sustained-use discounts automatically (up to 20% on N2 machine types). AWS and Azure require a Savings Plan or reservation [7].

## Ease of use

This is mostly my assessment, based on the product models in the sources:

- **Google Cloud (Cloud Run):** Simplest path for a container or Node/Python app. Google describes Cloud Run as requiring low operations and offers zonal redundancy [6]. Note that Google's own documentation recommends Cloud Run over App Engine for new users [search result, not fetched].
- **Azure (App Service):** Familiar PaaS model with Free, Basic, Premium and Isolated plans. Scaling up from the free tier to a custom domain is a single plan change [search result, not fetched]. Pricing depends on plan tier and instance count.
- **AWS:** Most services and the largest ecosystem, but the most choices to make. The Free plan blocks some services and the console has many cost-related pages. AWS's own guidance stresses budgets, billing alarms and cleanup of EC2, EBS, Elastic IPs and RDS snapshots [8].

## Conflicts and gaps

- **AWS credit expiry is inconsistent in AWS's own FAQ.** One section says credits expire 6 months after account creation, and another says 12 months [1]. Check the in-console credits page.
- **Price data is dated.** The managed-database and VM comparison is from October 2026 list prices in a single region [7]. Prices change and should be rechecked with each provider's pricing calculator.
- **Azure App Service B1 dollar price not verified.** Microsoft's page rendered the prices as "$-" [5].
- **Not verified:** AWS always-free numeric limits, AWS App Runner and Lightsail pricing, and independent ease-of-use reviews. The AWS and Google pages I fetched are vendor sources.
- **Source quality.** The AWS MVP architecture and cost tips come from an individual's community post [8]. The pricing comparison [7] is by an independent writer using vendor price APIs, but it is not a formal benchmark.
- **Suspicious content.** No fetched page contained instructions aimed at the reader. Search-result snippets were used only as leads.

## Bottom line

For a small web app with unpredictable low traffic, start on **Google Cloud Run** with a managed database, using the always-free allowances and the $300 credit. If you want a traditional always-on app with a fixed monthly cost and a Microsoft stack, use **Azure App Service Basic**. Choose **AWS** if you need its breadth or already know it. Set a budget alert on whichever you choose, and track egress and database costs from day one.

## Sources

1. [AWS Free Tier FAQs](https://aws.amazon.com/free/free-tier-faqs/)
2. [Explore Free Azure Services (Microsoft Azure)](https://azure.microsoft.com/en-us/pricing/free-services/)
3. [Free Trial and Free Tier Services and Products (Google Cloud)](https://cloud.google.com/free)
4. [Avoid charges with your Azure free account (Microsoft Learn)](https://learn.microsoft.com/en-us/azure/cost-management-billing/manage/avoid-charges-free-account)
5. [Pricing – App Service for Linux (Microsoft Azure)](https://azure.microsoft.com/en-us/pricing/details/app-service/linux/)
6. [Cloud Run pricing (Google Cloud)](https://cloud.google.com/run/pricing)
7. [AWS vs GCP vs Azure Pricing 2026: Real Cost Comparison (TechPlained)](https://www.techplained.com/aws-vs-gcp-vs-azure-pricing)
8. [AWS Free Tier in 2026: Build, Learn, and Avoid Surprise Charges (AWS Builder community post)](https://builder.aws.com/content/3JW3kTH5S2UOzu1rvebQ1SDin34)
