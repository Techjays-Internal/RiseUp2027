# React vs Vue vs Svelte vs Angular for a new dashboard (partial)

**Partial report** - research stopped early (the step limit was reached).

## Summary
I could only verify a few facts, and only from three pages: the State of JavaScript 2025 survey, Angular's official docs, and Svelte's official docs. I did not read official pages for React or Vue, so I have **insufficient evidence** for a full, sourced comparison. The points below are what I could confirm, and the recommendation at the end is a conditional framework, not a verified ranking.

## What I could verify

**React**
- React is the dominant framework in the State of JavaScript 2025 survey. The same survey says React also tops the list of things front-end developers struggle with. Other recurring pain points are poor performance, state management, and the complexity of the ecosystem [1].
- Practical implication for a dashboard: plan your state-management approach early, since the survey flags it as a common problem area [1]. This is an inference from the survey, not a React-specific test.

**Angular**
- Zoneless change detection is the default in Angular v21+. Angular's docs say zoneless improves performance, Core Web Vitals (less startup overhead and payload from Zone.js), debugging, and ecosystem compatibility [2].
- Zoneless apps depend on signals, OnPush components, and explicit change-detection notifications. Existing code that uses NgZone observables needs migration [2].
- Implication: Angular is opinionated and gives a more structured, batteries-included setup, but a team starting fresh will need to learn the signal-based model [2].

**Svelte**
- Svelte 5 introduced "runes" (for example `$state`). They are compiler keywords that need no import, and they did not exist before Svelte 5 [3].
- Implication: Svelte 5 code uses a different reactivity model than Svelte 4, so check which version your team and any tutorials target [3].

**Vue**
- Not verified. I did not read Vue's official docs or any Vue-specific source.

## Survey context
- The State of JavaScript 2025 says usage rankings were largely stable year over year, with satisfaction also stable apart from Qwik losing ranks. Solid had the highest satisfaction for five years running, but only about 10% of respondents use it [1]. Satisfaction and usage are not the same as fit for a dashboard.

## Unverified or conflicting leads (not used as sources)
- Search snippets from secondary blogs said Svelte is "rising fast" and Vue is "more stable than ever," and claimed Angular 22 shipped in June 2026 with OnPush as default. I did not read those pages, so treat these claims as unconfirmed.

## Insufficient evidence for
- Head-to-head performance benchmarks for dashboard workloads (large tables, real-time charts).
- Ecosystem depth for dashboard components (data grids, charting libraries) in each framework.
- Vue and React official documentation details, learning curve, and enterprise support.
- Hiring pool or cost comparisons.

## Suggested next steps
Before choosing, check: (1) your team's existing skills, since that often matters more than framework benchmarks; (2) whether you need a large off-the-shelf component/data-grid ecosystem; (3) how much structure you want enforced (Angular is most opinionated); (4) whether you need a benchmark on your own data volumes. A short prototype of your heaviest dashboard screen in two candidate frameworks would give better evidence than the sources I could read here.

## Sources

1. [State of JavaScript 2025: Front-end Frameworks](https://2025.stateofjs.com/en-US/libraries/front-end-frameworks/)
2. [Zoneless • Angular](https://angular.dev/guide/zoneless)
3. [What are runes? • Svelte Docs](https://svelte.dev/docs/svelte/what-are-runes)
