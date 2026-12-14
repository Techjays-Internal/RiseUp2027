# React vs Vue vs Svelte vs Angular for a new dashboard project

**Partial report** - research stopped early (the step limit was reached).

## Summary
No single framework is best. All four can ship a fast, maintainable dashboard, so the choice depends mainly on team size, hiring plans and how much structure you want [1]. I read only one comparison article (a consultancy blog) and two State of JS 2025 pages. I found no dashboard-specific benchmarks, so there is **insufficient evidence** on charting and data-grid library support, real-world performance, and long-term maintenance cost.

## Comparison (mostly from one secondary source [1])
| Framework | Best fit | Learning curve | Hiring pool |
|---|---|---|---|
| React | Widest hiring pool and richest ecosystem | Moderate. You must choose your own router, state and forms | Largest |
| Vue | Small to mid-size teams that want structure without heavy ceremony | Gentle | Smaller than React |
| Angular | Large, long-lived enterprise apps with many rotating contributors | Steepest | Smaller, concentrated in enterprise and FinTech |
| Svelte | Teams that prioritise small bundles and simplicity | Gentle once past the compiler model | Smallest |

- **Performance:** For most business apps and dashboards, all four are fast enough that users won't notice a difference. The real differences are bundle size and how much tuning is needed to avoid unnecessary re-renders [1].
- **React:** Its trade-off is that it is unopinionated, so codebases can diverge. Patterns have also shifted over time, from classes to hooks to server components [1].
- **Angular:** It is the most complete and opinionated of the four. It is TypeScript-based and ships DI, a router, forms and an HTTP client, which gives consistency on large teams [1].
- **Vue:** It has an official router, Pinia for state and Nuxt for SSR. Its ecosystem is smaller than React's [1].
- **Svelte:** It compiles away its runtime, giving smaller bundles, but it has the smallest ecosystem [1].

## Market context
- The State of JS 2025 survey reports React as the most used front-end framework at 83.6% [2].
- The same survey shows Next.js at 59% usage with mixed sentiment (21% positive, 17% negative) [2].
- Framework usage rankings were stable year over year [3].
- React also tops the list of front-end pain points, which the survey attributes partly to its dominance. Other pain points are performance, state management and ecosystem complexity [3].
- I did not see Vue, Angular or Svelte figures in the pages I read. For those, there is insufficient evidence.

## Tentative recommendation
These are my inferences from the sources above, not verified findings.
- **React:** Default choice if you want the easiest hiring and the broadest library choice (charts, grids). Agree conventions up front.
- **Angular:** Pick it for a large team on a multi-year internal or enterprise dashboard.
- **Vue:** Pick it for a small team that wants quick onboarding.
- **Svelte:** Pick it if bundle size matters and you accept a smaller talent pool.

## Caveats
- The comparison source [1] is a vendor-style blog, not an independent benchmark.
- I did not verify any claims about specific dashboard libraries.

## Sources

1. [Frontend Framework Comparison 2026 | Pharos Production](https://pharosproduction.com/insights/engineering/frontend-framework-comparison-2026/)
2. [State of JavaScript 2025 survey - InfoQ](https://www.infoq.com/news/2026/03/state-of-js-survey-2025/)
3. [State of JavaScript 2025: Front-end Frameworks](https://2025.stateofjs.com/en-US/libraries/front-end-frameworks/)
