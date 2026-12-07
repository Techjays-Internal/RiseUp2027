# React vs Vue vs Svelte vs Angular for a new dashboard (partial)

**Partial report** - research stopped early (the step limit was reached).

## Summary
I only read two sources: an InfoQ summary of State of JS 2025 and a LogRocket performance guide. Neither covers Svelte in detail. The evidence on Svelte is therefore insufficient, and I found no dashboard-specific benchmarks or charting-library comparisons. The points below are what the sources support.

## Findings
- **React**
  - It is the most used framework, at 83.6% in State of JS 2025 [1].
  - LogRocket recommends it when you need broad ecosystem support and flexibility, and when meta-framework features matter [2].
  - Its meta-framework Next.js has mixed sentiment (21% positive, 17% negative), and some respondents complain about its complexity [1].
  - React 19.2 and its compiler reduce manual memoization work [2].
- **Angular**
  - It is the most "everything included" option: CLI, routing, forms, HTTP client, dependency injection and testing [2].
  - LogRocket recommends it for large multi-team enterprise apps that need strict, uniform architecture [2].
  - The learning curve is steep, especially TypeScript and RxJS [2].
  - Signals and zoneless change detection are credited with roughly 20–30% faster UI updates, based on internal benchmarks [2].
  - Its SSR hydration was slower than Vue's and React's in LogRocket's example (89 ms vs 32 ms for Vue and 51 ms for React) [2].
- **Vue**
  - It has the lowest barrier to entry and can be adopted incrementally [2].
  - LogRocket recommends it for small-to-medium apps and fast prototyping [2].
  - Its fine-grained reactivity is efficient, and Vapor Mode (preview) aims to narrow the performance gap further [2].
  - Nuxt is the usual SSR option [2].
- **Svelte:** insufficient evidence. Neither source I read assessed it. The State of JS summary only says Solid.js had the highest satisfaction [1].
- **Tooling:** TypeScript is dominant (40% write exclusively in it), and Vite is the favoured build tool, with 98% satisfaction [1]. Every option here works with both.

## Tentative guidance (my inference, not directly verified)
- For a large team or a long-lived enterprise dashboard, Angular's structure fits well.
- For the widest ecosystem and hiring pool, choose React.
- For a small team that wants fast onboarding, choose Vue.
- Evaluate Svelte separately, since I have no evidence on it.
- Before deciding, check charting and data-grid library support for each framework.

## Caveats
- LogRocket's performance numbers are mostly the vendor's own traces or illustrative examples, not independent benchmarks.
- I did not read the js-framework-benchmark results.

## Sources

1. [State of JavaScript 2025 survey (InfoQ)](https://www.infoq.com/news/2026/03/state-of-js-survey-2025/)
2. [Angular vs. React vs. Vue.js: A performance guide for 2026 (LogRocket)](https://blog.logrocket.com/angular-vs-react-vs-vue-js-performance/)
