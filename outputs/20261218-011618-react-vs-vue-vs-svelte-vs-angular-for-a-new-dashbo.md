# React vs Vue vs Svelte vs Angular for a new dashboard (partial)

**Partial report** - research stopped early (the step limit was reached).

## Summary
No source I read says one framework is best for dashboards. The choice depends on team size, hiring plans and how much structure you need [2]. All four can build a fast, maintainable dashboard [2]. Here is how they compare.

## Key findings
- **React** has the largest hiring pool and the deepest ecosystem, including Next.js for server-side rendering. It is unopinionated, so your team must choose and maintain its own routing, state and form conventions [2]. The State of JS 2025 survey has React as the most-used framework at 83.6% [1]. The same survey lists React at the top of developer pain points, as the dominant framework [3]. Next.js had mixed sentiment: 21% positive and 17% negative [1].
- **Vue** suits small and mid-size teams that want curated official tooling (Pinia, Nuxt) and a gentle learning curve. Its hiring pool and ecosystem are smaller than React's [2].
- **Angular** is the most complete and opinionated of the four, with built-in dependency injection, router, forms and HTTP client. It has the steepest learning curve. It fits large, long-lived enterprise applications with many rotating contributors, and it is common in enterprise and FinTech [2].
- **Svelte** compiles away its runtime, giving smaller bundles and simple authoring. It has the smallest hiring pool and ecosystem of the four [2].
- **Performance:** for most business apps and dashboards, all four are fast enough that users won't notice a difference [2]. Bundle size and re-render tuning are where they differ [2].
- **Wider trends:** the framework landscape was stable in 2025 [3]. TypeScript is now dominant: 40% of respondents write exclusively in it [1]. Solid, which wasn't one of your four, had the highest satisfaction for the fifth year running [1][3].

## Tentative recommendation
This is my own inference from the sources, not something they state.
- Choose React if hiring speed and the availability of charting and data-grid libraries matter most.
- Choose Angular for a large, long-lived team that wants enforced structure.
- Choose Vue for a small team that wants a gentle learning curve.
- Choose Svelte only if you accept a smaller talent pool.

## Gaps and caveats
- I did not verify dashboard-specific factors: charting and data-grid library support, and real-world benchmarks for each framework. Evidence on these is insufficient.
- The Pharos article [2] is a vendor-style consultancy blog, and I read only the truncated first part. I did not read its Angular and Svelte trade-off sections or its decision guide.
- The survey figures cover usage and sentiment. They don't show which framework is best for a dashboard.
- I saw no conflicting evidence among the pages I read.

## Sources

1. [InfoQ: State of JavaScript 2025 survey](https://www.infoq.com/news/2026/03/state-of-js-survey-2025/)
2. [Frontend Framework Comparison 2026 | Pharos Production](https://pharosproduction.com/insights/engineering/frontend-framework-comparison-2026/)
3. [State of JavaScript 2025: Front-end Frameworks](https://2025.stateofjs.com/en-US/libraries/front-end-frameworks/)
