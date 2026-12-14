# React vs Vue vs Svelte vs Angular for a new dashboard project

**Partial report** - research stopped early (the step limit was reached).

## Summary
There is no single best choice. Sources agree the decision depends mostly on team size, hiring plans and how much structure you want, not on benchmarks. For a typical dashboard, React is the safest default. Angular suits a large, long-lived team. Vue suits a small or mid-size team that wants to move fast. Svelte suits a team that values small bundles and simplicity and accepts a smaller ecosystem.

## Findings
- **Performance:** For most business applications and dashboards, all four are fast enough that users won't notice a difference. The real differences are bundle size and how much tuning is needed to avoid needless re-renders as the app grows [1]. One vendor source gives 10K-row list rendering times of roughly 40–70 ms for React, Vue and Angular when virtualized. It says a well-optimized Angular app beats a poorly written React app, and that framework choice should not be a performance decision unless the app is highly data-intensive [3]. Those figures come from a consultancy and I could not verify them independently.
- **React:** It has the largest hiring pool and the deepest ecosystem. Next.js is the first-party-style meta-framework. It is unopinionated, so your team must choose and maintain its own routing, state and forms conventions [1]. It leads usage in State of JS 2025 at 83.6%. The same survey shows notable dissatisfaction with Next.js, with 21% positive and 17% negative sentiment [2]. Major UI libraries such as MUI and Ant Design treat React as first-class [3]. This matters for dashboards, which often depend on component and chart libraries.
- **Angular:** It is the most complete and opinionated of the four, with TypeScript, dependency injection, a router, forms and an HTTP client built in. It is common in enterprise and FinTech and keeps large, rotating teams consistent, but it has the steepest learning curve [1]. One source estimates 3–6 months to become productive, against 1–3 months for React and 1–2 months for Vue [3]. It suits teams with 10+ developers or a Java/.NET background [3].
- **Vue:** It is approachable, with clear docs, Pinia for state and Nuxt for SSR. Its hiring pool and ecosystem are smaller than React's [1]. One source says senior Vue hires take 40–60% longer to find [3].
- **Svelte:** It compiles away its runtime, which gives smaller bundles and simple authoring. It has the smallest hiring pool and ecosystem of the four, and SvelteKit is its meta-framework [1]. I found little independent data on Svelte, so I have **insufficient evidence** on its dashboard-specific library support (charts, data grids).

## Suggested rule of thumb
- Many contributors over many years, or strict consistency needed: **Angular**.
- Hiring speed, ecosystem breadth or a possible mobile app (React Native): **React** [3].
- Small team, fast time-to-market: **Vue**.
- Performance-sensitive and a small team that is comfortable with a niche stack: **Svelte**.

## Caveats
- Most comparison sources here are vendor or consultancy blogs [1][3] with possible commercial bias. The only independent source I read is the InfoQ summary of State of JS, which covers usage and sentiment but not a head-to-head comparison [2].
- I did not verify the hiring-share and timing numbers independently. The ~45/25/15% developer share and the bundle sizes in [3] are unverified.
- I did not research dashboard-specific needs such as charting, data grids or real-time updates, so there is insufficient evidence on those.

## Sources

1. [Frontend Framework Comparison 2026 | Pharos Production](https://pharosproduction.com/insights/engineering/frontend-framework-comparison-2026/)
2. [State of JavaScript 2025: Survey Reveals a Maturing Ecosystem - InfoQ](https://www.infoq.com/news/2026/03/state-of-js-survey-2025/)
3. [React vs Angular vs Vue 2026 — enterprise comparison (ARDURA)](https://ardura.consulting/blog/react-vs-angular-vs-vue-enterprise-2026/)
