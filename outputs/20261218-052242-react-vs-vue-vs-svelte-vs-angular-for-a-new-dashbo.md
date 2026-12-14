# React vs Vue vs Svelte vs Angular for a new dashboard (partial)

**Partial report** - research stopped early (the step limit was reached).

## Summary
I found no direct head-to-head benchmark or dashboard-specific comparison. My evidence covers only the State of JS 2025 survey and Angular 21 news. I found **insufficient evidence** to rank the four frameworks on performance, charting and data-grid ecosystems, or hiring. The points below are limited to what I read.

## What the sources support
- **React**: It is the most used front-end framework, at 83.6% of respondents in State of JS 2025 [1]. The survey says React's dominance also puts it at the top of developers' pain points. Other recurring issues were performance, state management and ecosystem complexity [2]. The meta-framework Next.js had mixed sentiment (21% positive, 17% negative) and drew complaints about complexity [1].
- **Angular**: It is described as an opinionated, TypeScript-first framework from Google. It is widely used in enterprise applications where long-term stability and structured architecture matter [3]. Angular 21 (Nov 2025) adds Signals-based reactivity and an experimental Signal Forms API. It also makes zoneless change detection the default, which reached stability in v20.2 [3]. Reviewers noted that two major releases a year can be a lot to keep up with [3]. The framework is also strongly typed, which fits TypeScript's growing dominance: 40% of respondents write exclusively in TypeScript [1].
- **Vue and Svelte**: **Insufficient evidence.** I did not read anything specific about them. The survey page said usage rankings were stable year on year [2]. It highlighted Solid, not Svelte or Vue, as the highest-satisfaction framework for five years running [1][2].
- **Tooling**: Vite is now widely used and has a 98% satisfaction score [1]. It is a common build tool for React, Vue and Svelte, but I did not verify its per-framework support.

## Tentative guidance (not verified by my sources)
- A large team that wants structure and long-term stability for a big dashboard may prefer Angular, based on how it is described in [3].
- React has the largest adoption [1], which probably means the broadest library choice, but I did not verify that for charts or grids.
- I could not confirm any recommendation for Vue or Svelte.

## Caveats
The sources are a survey summary and a news article, not benchmarks. Check bundle size, charting and grid libraries, and your team's skills with a small prototype.

## Sources

1. [State of JavaScript 2025 survey (InfoQ)](https://www.infoq.com/news/2026/03/state-of-js-survey-2025/)
2. [State of JavaScript 2025: Front-end Frameworks](https://2025.stateofjs.com/en-US/libraries/front-end-frameworks/)
3. [Google Ships Angular 21 (InfoQ)](https://www.infoq.com/news/2025/11/angular-21-released/)
