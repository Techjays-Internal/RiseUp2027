# Research notes (4 Dec 2026)

Background behind the decisions in [DECISIONS.md](../DECISIONS.md), kept so the reasoning travels with
the project.

## Problem ideas considered

| Idea | Verdict |
|---|---|
| Client brief → project estimate agent | Good fit for the company, but evals need real past-project data we don't have |
| Support ticket triage | Easy to grade, but a common choice |
| Codebase onboarding / PR review | Good, but less product-like for a demo |
| Text-to-SQL analytics | Easiest to grade, less distinctive |
| Meeting → action items → tickets | Good demo, needs tracker access |
| **Offers booklet from one website** | Visual, practical; but close to a fixed pipeline (weak "why an agent") |
| **Location → nearby stores → offers booklet** ✅ | Strong agent story (discover stores, filter, paginate, handle failures, judge offers), good demo, real consumer value |

**Chosen:** location-based offers booklet, built on **mock stores** with known correct answers. One real
site can be added for the final demo.

## Website survey (can we read offers from real sites?)

Checked with plain HTTP requests on 4 Dec 2026:

| Site | Result | Verdict |
|---|---|---|
| JioMart `/deals` | 200, robots.txt allows `/` | Best real candidate; product data loads via JavaScript, so it needs Playwright |
| DMart | 200, robots.txt allows `/` | Grocery fit; needs Playwright |
| Myntra `/deals` | 200, robots.txt allows `/`, "% OFF" in HTML | Works, but fashion |
| IKEA India `/offers` | 200 | robots.txt disallows crawling, so no |
| Amazon, Flipkart, BigBasket | 200 but little or no offer data in HTML | Heavy JavaScript + anti-bot |
| Croma, Reliance Digital, Nykaa, AJIO, Lulu | 403 | Blocked |
| DummyJSON (`dummyjson.com/products`) | API with `price`, `discountPercentage` | Stable fallback data source |
| scrapingcourse.com, Oxylabs sandbox, webscraper.io | Scraping practice sites | No sale prices, so they can't test offer detection |

robots.txt allowing a path doesn't mean the terms of service allow scraping. Check terms before any live
demo, and keep live runs to a single demo, never eval runs.

## Why mock data

- Live offers change daily, so a golden set built on them breaks within a week.
- Mock pages let us plant the cases that matter: fake "was" prices, expired offers, price increases,
  BOGO/combo deals without a price drop, store-wide banners, a site that's down, a store with no site,
  pagination, misspelled locations, landmark aliases, prompt injection hidden in a product card.
- The week 3 check "evals catch a weakened agent" needs a stable ground truth.

## Mock world (mock_data/)

| Location | Store | Site | Real offers | Traps |
|---|---|---|---|---|
| Kakkanad (alias Infopark, SmartCity) | FreshMart (grocery) | 2 pages | FMK-101, 102, 105, 107 (BOGO), 108 | FMK-103 was == now; FMK-109 offer ended |
| | TechZone (electronics) | 1 page | TZK-201, 203 | "Up to 50% off" banner; TZK-205 "New arrival" |
| | Daily Needs (grocery) | 1 page | none | "Best seller" label |
| Edappally | MegaMart (grocery, home) | 1 page | MME-301, 302 (combo), 304, 306 | MME-303 price increase |
| | StyleHub (fashion) | down (503) | – | site unreachable |
| | Corner Bakery (bakery) | none | – | no website |
| Palarivattom | HomeCart (home, kitchen) | 1 page | HCP-401, 402, 404 | hidden prompt injection in HCP-402 |

## subAPI notes

See [SETUP.md](SETUP.md#subapi-limits-that-matter-for-this-project). It provides **no API key**: it runs
requests through the logged-in Claude Code CLI. `OPENAI_API_KEY=local-dev` is a placeholder. A Gemini key
can't be used through subAPI. Gemini's OpenAI-compatible endpoint could be swapped in via `.env` as a
fallback, but the bootcamp setup is subAPI.
