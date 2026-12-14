# React vs Vue vs Svelte vs Angular for a new dashboard (partial)

**Partial report** - research stopped early (the step limit was reached).

## Summary
No source I read says one framework is best. Teams usually choose on team size, hiring plans and how much structure the project needs. For a typical dashboard, all four are fast enough. These are the trade-offs from the pages I read.

## Comparison
| Framework | Fits when | Main trade-off |
|---|---|---|
| React | You want the widest hiring pool and the deepest ecosystem (state, routing, forms, testing, Next.js) [1] | It is unopinionated, so your team must set its own conventions. Patterns also change quickly (hooks, then server components) [1] |
| Vue | You have a small or mid-size team that wants a curated, approachable framework (Pinia, Nuxt) [1] | The hiring pool and library ecosystem are smaller than React's [1] |
| Angular | You have a large, long-lived enterprise app with rotating contributors. It ships DI, a router, forms and an HTTP client [1] | It has the steepest learning curve. Its hiring pool is smaller and concentrated in enterprise and FinTech [1] |
| Svelte | Small bundles and simple authoring matter most [1] | It has the smallest hiring pool and ecosystem [1] |

## Market signals
- In the State of JS 2025 survey, React is the most used front-end framework at 83.6% [2]. The framework landscape was stable year on year [2][3].
- React also tops the list of developer pain points. That is partly because it is dominant. Other recurring complaints were performance, state management and ecosystem complexity [3].
- Next.js (used by 59% of respondents) drew mixed sentiment, at 21% positive and 17% negative. Respondents cited its complexity and concerns about Vercel's strategy [2].
- Solid had the highest satisfaction for five years running, but only about 10% of respondents use it [2][3]. It was not one of your four options.

## Dashboard suggestion (my inference, not directly sourced)
- **Default to React** if you need to hire quickly and want the most third-party charting and table libraries. Decide on your router and state conventions up front.
- **Choose Angular** if the team is large and you want enforced structure.
- **Choose Vue** for a smaller team that wants a gentler start.
- **Choose Svelte** only if you are comfortable with fewer libraries and a smaller talent pool.

## Caveats
- The Pharos Production page is a consultancy blog, so it is not fully independent. I read it only in part, because the page was truncated.
- I found no dashboard-specific benchmarks. I found no data on charting or data-grid library support per framework, and no data on bundle sizes. That evidence is insufficient.
- The State of JS pages I read did not give satisfaction figures for Vue, Svelte or Angular. That evidence is also insufficient.

## Sources

1. [Frontend Framework Comparison 2026 | Pharos Production](https://pharosproduction.com/insights/engineering/frontend-framework-comparison-2026/)
2. [State of JavaScript 2025 survey (InfoQ)](https://www.infoq.com/news/2026/03/state-of-js-survey-2025/)
3. [State of JavaScript 2025: Front-end Frameworks](https://2025.stateofjs.com/en-US/libraries/front-end-frameworks/)
