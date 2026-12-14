# Discovery brief: ex01-vague-agentic-merchant

## Known

- **goal**: Dana Whitfield (VP Digital Engineering) wants to explore an "agentic merchant" for the direct-to-consumer site. [01-notes:5]
- **fact**: Dana described the idea as "agents handling the storefront" but did not say which parts. [01-notes:6]
- **fact**: Dana added "maybe the buying side too" and did not explain what that means. [01-notes:7]
- **fact**: The direct-to-consumer site runs on Salesforce Commerce Cloud. [01-notes:8]
- **fact**: The catalog has roughly 40,000 SKUs across seasonal collections. [01-notes:9]
- **fact**: Merchandising updates are done by hand by a team of six merchandisers. [01-notes:10]
- **goal**: Dana would like something to show the leadership team in Q2 next year. [01-notes:11]
- **fact**: Budget and team size were not discussed. [01-notes:12]
- **fact**: Agreed next step: Techjays will come back with ideas and questions. [01-notes:13]

## Unknown & questions

- **question**: Which parts of the storefront should agents handle? Options include product content and merchandising updates, search and recommendations, pricing and promotions, customer-facing shopping assistant, and customer service. Ask Dana to rank them and name the pain point that matters most. [01-notes:6]
- **assumption**: We would be assuming 'agentic merchant' means automating the work of the six merchandisers (catalog updates, collection setup, content), not a shopper-facing agent. Confirm which one Dana means, or whether it is both. [01-notes:5] [01-notes:10]
- **question**: What does 'maybe the buying side too' mean? It could be inventory buying and replenishment, supplier or wholesale purchasing, assortment planning, or helping customers buy. Who owns that function at Columbia, and is it in scope for the Q2 demo? [01-notes:7]
- **gap**: No budget, team size, or commercial model was discussed. We need the budget range for a Q2 demo versus a full build, who will fund it, and which client engineers, merchandisers, or product owners will work with us. [01-notes:12]
- **question**: What does 'something to show the leadership team in Q2 next year' need to be: a slide concept, a clickable prototype, a working demo on real catalog data, or a pilot on the live site? What is the exact date, who is in the audience, and what decision should it support? [01-notes:11]
- **gap**: No success metrics are defined. We need to know whether the target is merchandiser hours saved, time to publish collections, conversion, AOV, or catalog data quality, and what the current baselines are.
- **gap**: The Salesforce Commerce Cloud setup is unknown: the version, whether it is SFRA or headless/PWA Kit, which APIs and sandbox access we would get, and whether PIM, OMS, ERP, or search tools sit alongside it. Agents depend on these integrations. [01-notes:8]
- **gap**: The current merchandising workflow is undocumented. We need to know what the six merchandisers do by hand each week, which tools they use, how seasonal changes are handled across about 40,000 SKUs, and what approval steps exist.
- **gap**: Governance and risk are not covered. We need to know what autonomy agents may have (suggest only, or publish live), who approves changes, what brand and pricing guardrails apply, and any compliance, privacy, or AI policy constraints. Also unknown are the markets and regions and whether the site is multi-language.
- **doc_request**: Ask for a sample catalog export with a representative set of SKUs and attributes, the merchandising calendar for seasonal collections, merchandiser process documents or SOPs, and the current site traffic and performance metrics.
- **question**: Who besides Dana is a stakeholder or decision-maker (merchandising lead, ecommerce, IT/security, buying)? Has Columbia already tried or evaluated other AI vendors or internal efforts for this?

## Landscape

- Salesforce's Agentic Merchandising (Agentforce Skills for Merchandising) is a semiautonomous assistant in Commerce that reports KPIs such as AOV and conversion, and creates promotions, including text, terms and backend configuration, for a merchandiser to review and activate. It requires Salesforce generative AI, Agentforce, bots and Data 360 to be enabled, and it covers promotions and insights rather than catalog or content updates. (https://trailhead.salesforce.com/content/learn/modules/agentforce-merchant-quick-look/get-to-know-your-merchant-agent)
- The B2C Commerce MCP Shopper Service (pilot) lets external AI assistants such as ChatGPT and Claude search the catalog, view product details, build a cart and link to checkout. It needs SLAS and SCAPI onboarding and a Salesforce account executive. Salesforce lists connecting it to Agentforce as not currently supported. This is the 'buying side' option for helping customers buy, and it depends on the client's SFCC setup (SLAS, SCAPI, PWA Kit). (https://developer.salesforce.com/docs/commerce/b2c-commerce/guide/agentic-mcp-shopper-tools-quick-start.html)
- The same Salesforce doc says a separate Agentforce Shopper Agent offering adds a conversational shopping chat to the storefront. A demo shopper agent uses the OpenAI GPT API and A2A JSON-RPC calls from a chat UI. This gives a shopper-facing option for a Q2 demo. (https://developer.salesforce.com/docs/commerce/b2c-commerce/guide/agentic-mcp-shopper-tools-quick-start.html)
- G-Star used Grid Dynamics' generative AI catalog enrichment, which turns structured attributes and images into brand-aligned product descriptions. Onboarding dropped from weeks to days, and one human-in-the-loop validation step replaced multiple review cycles. This is a comparable pattern for automating merchandiser content work, with human approval as the governance model. (https://www.griddynamics.com/blog/g-star-ai-catalog-enrichment-case-study)
- NVIDIA offers a Retail Catalog Enrichment Blueprint that generates product descriptions, variation images and 3D assets, with automated quality assessment. It could serve as a reference architecture for a prototype on real catalog data. (https://build.nvidia.com/nvidia/retail-catalog-enrichment)
- Salesforce has rebranded Commerce Cloud as Agentforce Commerce, covering B2C, D2C and B2B. Its announcements describe agents that connect to external AI apps, including a partnership with OpenAI to let shoppers buy inside ChatGPT. Which edition and version the client runs will affect which agentic features are available. (https://www.salesforce.com/news/stories/agentforce-commerce-announcement/)
- Salesforce's agentic commerce page describes an agentic commerce protocol, meaning rules and standards for autonomous software agents to transact on behalf of users or businesses. This is one reading of 'maybe the buying side too'. (https://www.salesforce.com/commerce/ai/agentic-commerce/)

## Options

### O1. Merchandiser copilot for catalog and collection work

Agents take over the manual catalog, content and collection-setup work done by the six merchandisers, drafting product content and assembling seasonal collections across the roughly 40,000 SKUs. A human approves every change before it publishes, following the pattern in the G-Star case. A Q2 demo would run on a sample of real catalog data, possibly using the NVIDIA blueprint as a reference architecture. This depends on the assumption that 'agentic merchant' means automating merchandiser work rather than a shopper-facing agent (U2).

Trade-offs:
- Targets the one pain point we know exists (manual updates by six merchandisers), but we have not yet confirmed it is the priority Dana has in mind.
- Needs a sample catalog export, the merchandising calendar and merchandiser SOPs, none of which we have yet (U8, U10).
- Human-in-the-loop approval keeps governance and brand risk low and is a proven pattern, but it limits the headline 'autonomy' for a leadership demo.
- Salesforce's own merchandising agent covers promotions and insights, not catalog or content, so this would likely be a custom build or partner tooling and would need SFCC API access (U7).

Based on: K1, K2, K5, K6, K7, L4, L5

### O2. Shopper-facing assistant on the storefront

The agent faces customers, offering conversational shopping on the D2C site and possibly letting external assistants such as ChatGPT or Claude search the catalog and build carts. This could be done with Salesforce's Agentforce Shopper Agent or a custom chat UI over the MCP Shopper Service. It reads 'agents handling the storefront' and 'the buying side' as helping customers buy. This depends on the assumption that Dana means a customer-visible agent (U2, U3).

Trade-offs:
- Gives the most visible leadership demo, with an interactive conversation that is easy to show.
- The MCP Shopper Service is a pilot, needs SLAS and SCAPI onboarding and a Salesforce account executive, and is not currently supported with Agentforce, so there is dependency and maturity risk.
- Feasibility depends on the client's SFCC edition and setup (SFRA vs PWA Kit), which is unknown (U7).
- Does not reduce the merchandisers' manual workload, and customer-facing behaviour raises brand, privacy and AI-policy questions (U9).

Based on: K1, K2, K3, K4, K7, L2, L3, L6

### O3. Native Salesforce agentic merchandising, configured and extended

Instead of building from scratch, enable Salesforce's Agentic Merchandising on the existing Commerce Cloud site, where it reports KPIs and drafts promotions for merchandisers to review and activate. Techjays would configure it, add integrations, and extend it where it falls short, such as catalog content. This reads the idea as a merchandiser-side agent that stays inside the Salesforce platform. It depends on the client's edition and licensing allowing Agentforce, generative AI and Data 360 (U7).

Trade-offs:
- Likely the fastest path to something working on the live platform, with less custom engineering.
- Requires Salesforce generative AI, Agentforce, bots and Data 360 to be enabled, which carries licensing cost and a possible Salesforce dependency, and budget is undiscussed (U4).
- Covers promotions and insights only, so it would not address the manual catalog and content updates unless we add custom work.
- Ties the result to Salesforce's roadmap, and the available features depend on the client's edition after the Agentforce Commerce rebrand.

Based on: K1, K4, K6, K7, L1, L6

## Run notes

- none
